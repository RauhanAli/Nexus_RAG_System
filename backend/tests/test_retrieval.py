"""Dense, BM25 and end-to-end retrieval against PostgreSQL + pgvector."""
import math
import uuid

from sqlalchemy import select

from app.core.access import AccessContext
from app.db import SessionLocal
from app.models import DocumentChunk, KnowledgeIndex, RetrievalPipeline
from app.observability.tracing import StageTimer
from app.providers.embeddings import HashEmbedding
from app.retrieval.config import PipelineConfig
from app.retrieval.dense import dense_search
from app.retrieval.engine import RetrievalEngine
from app.retrieval.sparse import PostgresBM25
from tests.conftest import HANDBOOK_MD, SECURITY_MD, upload


def _setup(make_user):
    c, user, ws = make_user("Retrieval")
    upload(c, "handbook.md", HANDBOOK_MD)
    upload(c, "security.md", SECURITY_MD)
    db = SessionLocal()
    idx = db.execute(select(KnowledgeIndex).where(KnowledgeIndex.workspace_id == uuid.UUID(ws))).scalar_one()
    ctx = AccessContext(uuid.UUID(user["id"]), uuid.UUID(ws), "owner")
    return c, db, idx, ctx


def test_dense_search_returns_similarity_ordered_hits(make_user):
    _, db, idx, ctx = _setup(make_user)
    qv = HashEmbedding().embed_query("full-disk encryption laptops").vectors[0]
    hits = dense_search(db, ctx, idx.id, idx.embedding_dim, qv, top_k=5)
    assert hits and all(a.score >= b.score for a, b in zip(hits, hits[1:]))
    top = db.get(DocumentChunk, hits[0].chunk_id)
    assert "encryption" in top.text
    assert [h.rank for h in hits] == list(range(1, len(hits) + 1))
    # Threshold filters weak hits.
    assert all(h.score >= 0.99 for h in dense_search(db, ctx, idx.id, idx.embedding_dim, qv, 5, threshold=0.99))
    db.close()


def test_bm25_matches_hand_computation(make_user):
    _, db, idx, ctx = _setup(make_user)
    db.refresh(idx)
    bm = PostgresBM25(db, ctx, idx, k1=1.2, b=0.75)
    hits = bm.search("parental leave caregivers", top_k=10)
    assert hits
    top = db.get(DocumentChunk, hits[0].chunk_id)
    assert "caregivers" in top.text
    # Recompute the top score by hand from tsvector statistics.
    terms = bm.query_terms("parental leave caregivers")
    rows = db.execute(select(DocumentChunk).where(DocumentChunk.index_id == idx.id)).scalars().all()
    from sqlalchemy import text as sql

    def tf(chunk_id, lex):
        r = db.execute(sql("SELECT coalesce(array_length(positions,1),0) FROM document_chunks c, unnest(c.tsv) u WHERE c.id=:i AND u.lexeme=:l"),
                       {"i": chunk_id, "l": lex}).scalar()
        return r or 0

    n, avgdl = len(rows), sum(r.term_count for r in rows) / len(rows)
    assert idx.chunk_count == n and abs(idx.avg_chunk_terms - avgdl) < 1e-6
    expected = 0.0
    for lex in terms:
        df = sum(1 for r in rows if tf(r.id, lex) > 0)
        f = tf(top.id, lex)
        if f:
            idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
            expected += idf * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * top.term_count / avgdl))
    assert abs(hits[0].score - expected) < 1e-4
    assert set(hits[0].matched_terms) <= set(terms)
    assert bm.search("zzzxqv nonexistentterm", 5) == []
    db.close()


def test_engine_hybrid_trace_and_stage_details(make_user):
    _, db, idx, ctx = _setup(make_user)
    cfg = PipelineConfig(final_top_k=3, context_token_budget=400)
    out = RetrievalEngine(db, ctx, idx, cfg).retrieve("pto vacation days", None, StageTimer(ctx.workspace_id))
    assert out.query.rewritten and "paid time off" in out.query.rewritten  # rules rewrite expanded the acronym
    assert {"query.process", "retrieve.dense", "retrieve.sparse", "retrieve.fusion", "context.assemble"} <= set(out.stages)
    assert out.ranked[0].fusion_rank == 1 and out.ranked[0].final_rank == 1
    assert 1 <= len(out.context) <= 3
    assert out.stages["context.assemble"]["tokens"] <= 400
    assert [c.context_marker for c in out.context] == list(range(1, len(out.context) + 1))
    db.close()


def test_api_search_returns_scores_citations_and_trace(make_user):
    c, db, idx, ctx = _setup(make_user)
    r = c.post("/api/search", json={"query": "How many weeks of parental leave do primary caregivers get?"})
    assert r.status_code == 200, r.text
    body = r.json()
    top = body["results"][0]
    for key in ("chunk_id", "document_title", "dense_score", "bm25_score", "fusion_rank", "final_rank", "snippet"):
        assert key in top
    assert body["answer"]["provider"] == "extractive"
    if not body["answer"]["abstained"]:
        assert body["answer"]["citations"] and all(ci["verified"] for ci in body["answer"]["citations"])
    trace = c.get(f"/api/search/{body['id']}/trace").json()
    names = {s["name"] for s in trace["spans"]}
    assert {"search.request", "query.embed", "retrieve.dense", "retrieve.sparse", "retrieve.fusion", "context.assemble"} <= names
    assert len({s["span_id"] for s in trace["spans"]}) == len(trace["spans"])
    root = next(s for s in trace["spans"] if s["parent_span_id"] is None)
    assert root["name"] == "search.request"
    assert c.post(f"/api/search/{body['id']}/feedback", json={"rating": "up"}).json()["feedback"] == "up"
    db.close()


def test_local_cross_encoder_reranks(make_user):
    """Exercises the real ONNX cross-encoder (cached locally after first download)."""
    c, db, idx, ctx = _setup(make_user)
    pid = db.execute(select(RetrievalPipeline.id).where(RetrievalPipeline.workspace_id == ctx.workspace_id)).scalar()
    p = c.get(f"/api/pipelines/{pid}").json()
    cfg = p["config"] | {"rerank_provider": "local", "rerank_model": "Xenova/ms-marco-MiniLM-L-6-v2"}
    r = c.put(f"/api/pipelines/{pid}", json={"name": p["name"], "index": {k: p["index"][k] for k in ("chunk_size", "chunk_overlap", "embedding_provider", "embedding_model")},
                                             "config": cfg, "change_note": "enable reranker"})
    assert r.status_code == 200, r.text
    assert r.json()["current_version"] == 2 and r.json()["impact"]["requires_reindex"] is False
    body = c.post("/api/search", json={"query": "Do laptops need disk encryption?"}).json()
    assert body["results"][0]["rerank_score"] is not None
    assert "encryption" in body["results"][0]["snippet"]
    assert "retrieve.rerank" in body["stage_timings"]["timings_ms"]
    db.close()

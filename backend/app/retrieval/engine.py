"""Retrieval engine: orchestrates stages 1–6 and records what each stage did."""
from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access import AccessContext, readable_document_ids
from app.models import Document, DocumentChunk, KnowledgeIndex
from app.observability.tracing import StageTimer
from app.providers.embeddings import get_embedder
from app.providers.rerankers import get_reranker
from app.providers.tokens import count_tokens
from app.retrieval.config import PipelineConfig
from app.retrieval.dense import dense_search
from app.retrieval.filters import SearchFilters
from app.retrieval.fusion import rrf, weighted
from app.retrieval.query import ProcessedQuery, process_query
from app.retrieval.sparse import PostgresBM25
from app.retrieval.text import jaccard, shingles, split_sentences


def windows(text: str, size: int = 3, stride: int = 2) -> list[str]:
    sents = split_sentences(text)
    if len(sents) <= size:
        return [text]
    return [" ".join(sents[i : i + size]) for i in range(0, len(sents) - size + stride, stride) if sents[i : i + size]]


def rerank_scores(reranker, query: str, cands: list, granularity: str) -> tuple[list[float], int]:
    """Chunk-level or MaxP scoring. MaxP matches the short passages cross-encoders are trained on."""
    if granularity == "chunk":
        return reranker.score(query, [f"{c.context_header}\n{c.text}" for c in cands]), len(cands)
    owners, texts = [], []
    for i, c in enumerate(cands):
        for w in windows(c.text):
            owners.append(i)
            texts.append(f"{c.context_header}\n{w}")
    flat = reranker.score(query, texts)
    best = [0.0] * len(cands)
    for i, s in zip(owners, flat):
        best[i] = max(best[i], s)
    return best, len(texts)


@dataclass
class Candidate:
    chunk_id: str
    document_id: str
    document_title: str
    source_type: str
    text: str
    context_header: str
    ordinal: int
    page_start: int | None
    page_end: int | None
    section: str | None
    document_date: str | None
    superseded: bool = False
    dense_score: float | None = None
    dense_rank: int | None = None
    bm25_score: float | None = None
    bm25_rank: int | None = None
    matched_terms: list[str] = field(default_factory=list)
    fusion_score: float | None = None
    fusion_rank: int | None = None
    rerank_score: float | None = None
    rerank_rank: int | None = None
    final_rank: int | None = None
    in_context: bool = False
    context_marker: int | None = None
    excluded_reason: str | None = None

    def public(self, snippet_chars: int = 600) -> dict:
        d = asdict(self)
        d["snippet"] = self.text[:snippet_chars]
        d.pop("text")
        return d


@dataclass
class RetrievalOutcome:
    query: ProcessedQuery
    ranked: list[Candidate]
    context: list[Candidate]
    stages: dict[str, dict]
    embedding_tokens: int = 0
    abstain_reason: str | None = None


class RetrievalEngine:
    def __init__(self, db: Session, ctx: AccessContext, index: KnowledgeIndex, config: PipelineConfig):
        self.db, self.ctx, self.index, self.cfg = db, ctx, index, config

    def retrieve(self, query: str, filters: SearchFilters | None, timer: StageTimer, llm_rewriter=None) -> RetrievalOutcome:
        cfg, stages = self.cfg, {}

        # ---- Stage 1: query processing
        with timer.stage("query.process", mode=cfg.query_rewrite) as span:
            pq = process_query(query, cfg.query_rewrite)
            if cfg.query_rewrite == "llm":
                if llm_rewriter is not None:
                    pq.rewritten, pq.method = llm_rewriter(pq.normalized), "llm"
                else:
                    pq.method = "none (no LLM provider configured)"
            span.set_attribute("rewritten", bool(pq.rewritten))
        stages["query.process"] = {"method": pq.method, "original": pq.original, "normalized": pq.normalized,
                                   "rewritten": pq.rewritten, "expansions": pq.expansions}
        q = pq.effective

        dense_hits, sparse_hits, emb_tokens = [], [], 0
        # ---- Stage 2: dense retrieval
        if cfg.dense_enabled:
            with timer.stage("query.embed", provider=self.index.embedding_provider, model=self.index.embedding_model) as span:
                emb = get_embedder(self.index.embedding_provider, self.index.embedding_model).embed_query(q)
                emb_tokens = emb.tokens
                span.set_attribute("dim", len(emb.vectors[0]))
            stages["query.embed"] = {"provider": self.index.embedding_provider, "model": self.index.embedding_model,
                                     "dim": self.index.embedding_dim, "tokens": emb.tokens}
            with timer.stage("retrieve.dense", top_k=cfg.dense_top_k, index_id=str(self.index.id)) as span:
                dense_hits = dense_search(self.db, self.ctx, self.index.id, self.index.embedding_dim, emb.vectors[0],
                                          cfg.dense_top_k, filters, cfg.similarity_threshold)
                span.set_attribute("hits", len(dense_hits))
            stages["retrieve.dense"] = {"top_k": cfg.dense_top_k, "hits": len(dense_hits), "threshold": cfg.similarity_threshold,
                                        "top_score": dense_hits[0].score if dense_hits else None}

        # ---- Stage 3: sparse retrieval
        if cfg.sparse_enabled:
            with timer.stage("retrieve.sparse", top_k=cfg.bm25_top_k, k1=cfg.bm25_k1, b=cfg.bm25_b) as span:
                bm25 = PostgresBM25(self.db, self.ctx, self.index, cfg.bm25_k1, cfg.bm25_b)
                sparse_hits = bm25.search(q, cfg.bm25_top_k, filters)
                span.set_attribute("hits", len(sparse_hits))
            stages["retrieve.sparse"] = {"top_k": cfg.bm25_top_k, "hits": len(sparse_hits), "k1": cfg.bm25_k1, "b": cfg.bm25_b,
                                         "top_score": sparse_hits[0].score if sparse_hits else None}

        # ---- Stage 4: fusion
        with timer.stage("retrieve.fusion", strategy=cfg.fusion_strategy) as span:
            if cfg.fusion_strategy == "rrf":
                fused = rrf([([h.chunk_id for h in dense_hits], cfg.dense_weight), ([h.chunk_id for h in sparse_hits], cfg.sparse_weight)], cfg.rrf_k)
            else:
                fused = weighted([({h.chunk_id: h.score for h in dense_hits}, cfg.dense_weight), ({h.chunk_id: h.score for h in sparse_hits}, cfg.sparse_weight)])
            span.set_attribute("candidates", len(fused))
        overlap = len({h.chunk_id for h in dense_hits} & {h.chunk_id for h in sparse_hits})
        stages["retrieve.fusion"] = {"strategy": cfg.fusion_strategy, "rrf_k": cfg.rrf_k if cfg.fusion_strategy == "rrf" else None,
                                     "candidates": len(fused), "overlap_dense_sparse": overlap,
                                     "weights": {"dense": cfg.dense_weight, "sparse": cfg.sparse_weight}}

        cands = self._hydrate([f.chunk_id for f in fused])
        by_id = {c.chunk_id: c for c in cands}
        for h in dense_hits:
            if c := by_id.get(str(h.chunk_id)):
                c.dense_score, c.dense_rank = round(h.score, 6), h.rank
        for h in sparse_hits:
            if c := by_id.get(str(h.chunk_id)):
                c.bm25_score, c.bm25_rank, c.matched_terms = h.score, h.rank, h.matched_terms
        for f in fused:
            if c := by_id.get(str(f.chunk_id)):
                c.fusion_score, c.fusion_rank = f.score, f.rank
        ranked = sorted(cands, key=lambda c: c.fusion_rank or 10**6)

        # ---- Stage 5: reranking
        reranker = get_reranker(cfg.rerank_provider, cfg.rerank_model)
        if reranker is not None and ranked:
            head, tail = ranked[: cfg.rerank_top_n], ranked[cfg.rerank_top_n :]
            with timer.stage("retrieve.rerank", provider=reranker.name, model=reranker.model, inputs=len(head),
                             granularity=cfg.rerank_granularity) as span:
                scores, pairs = rerank_scores(reranker, q, head, cfg.rerank_granularity)
                span.set_attribute("pairs_scored", pairs)
            for c, s in zip(head, scores):
                c.rerank_score = round(s, 6)
            head.sort(key=lambda c: -(c.rerank_score or 0))
            for i, c in enumerate(head, start=1):
                c.rerank_rank = i
            ranked = head + tail
            stages["retrieve.rerank"] = {"provider": reranker.name, "model": reranker.model, "inputs": len(head),
                                         "granularity": cfg.rerank_granularity, "pairs_scored": pairs,
                                         "top_score": head[0].rerank_score if head else None}
        if cfg.demote_superseded and any(c.superseded for c in ranked):
            ranked = [c for c in ranked if not c.superseded] + [c for c in ranked if c.superseded]
            stages["lifecycle"] = {"demoted_superseded": sum(1 for c in ranked if c.superseded)}
        for i, c in enumerate(ranked, start=1):
            c.final_rank = i

        # ---- Evidence gate
        abstain_reason = self._evidence_gate(ranked, reranker is not None)

        # ---- Stage 6: context construction
        with timer.stage("context.assemble", budget=cfg.context_token_budget, max_passages=cfg.final_top_k) as span:
            context, ctx_stats = self._assemble(ranked)
            span.set_attribute("passages", len(context))
            span.set_attribute("tokens", ctx_stats["tokens"])
        stages["context.assemble"] = ctx_stats
        return RetrievalOutcome(pq, ranked, context, stages, emb_tokens, abstain_reason)

    # ------------------------------------------------------------------ helpers

    def _hydrate(self, ids: list[uuid.UUID]) -> list[Candidate]:
        if not ids:
            return []
        rows = self.db.execute(
            select(DocumentChunk, Document.title, Document.source_type, Document.doc_metadata)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(DocumentChunk.id.in_(ids), DocumentChunk.workspace_id == self.ctx.workspace_id)
        ).all()
        out = []
        for ch, title, stype, meta in rows:
            out.append(
                Candidate(
                    chunk_id=str(ch.id), document_id=str(ch.document_id), document_title=title, source_type=stype,
                    text=ch.text, context_header=ch.context_header, ordinal=ch.ordinal, page_start=ch.page_start,
                    page_end=ch.page_end, section=ch.section, document_date=(meta or {}).get("effective_date"),
                    superseded=(meta or {}).get("status") == "superseded",
                )
            )
        return out

    def _evidence_gate(self, ranked: list[Candidate], reranked: bool) -> str | None:
        if not ranked:
            return "No passages matched the query"
        top = ranked[0]
        if reranked and top.rerank_score is not None and top.rerank_score < self.cfg.abstain_rerank_threshold:
            return f"Best reranker relevance {top.rerank_score:.3f} is below the threshold {self.cfg.abstain_rerank_threshold}"
        if not reranked and self.cfg.dense_enabled:
            best_dense = max((c.dense_score or 0) for c in ranked)
            if best_dense < self.cfg.abstain_dense_threshold and not any(c.bm25_rank for c in ranked[:3]):
                return f"Best dense similarity {best_dense:.3f} is below the threshold {self.cfg.abstain_dense_threshold}"
        return None

    def _assemble(self, ranked: list[Candidate]) -> tuple[list[Candidate], dict]:
        cfg = self.cfg
        pool = ranked[: max(cfg.final_top_k * 4, 20)]
        # Defence in depth: SQL already enforced ACLs; re-verify before anything reaches a model.
        allowed = readable_document_ids(self.db, self.ctx, list({uuid.UUID(c.document_id) for c in pool}))
        selected: list[Candidate] = []
        seen: list[set] = []
        used, dropped_acl, dropped_dupe, dropped_budget = 0, 0, 0, 0
        for c in pool:
            if len(selected) >= cfg.final_top_k:
                break
            if uuid.UUID(c.document_id) not in allowed:
                c.excluded_reason, dropped_acl = "unauthorized", dropped_acl + 1
                continue
            sh = shingles(c.text)
            if any(jaccard(sh, s) >= cfg.dedupe_threshold for s in seen):
                c.excluded_reason, dropped_dupe = "duplicate", dropped_dupe + 1
                continue
            cost = count_tokens(c.context_header + "\n" + c.text) + 12
            if used + cost > cfg.context_token_budget:
                c.excluded_reason, dropped_budget = "token_budget", dropped_budget + 1
                continue
            used += cost
            seen.append(sh)
            c.in_context, c.context_marker = True, len(selected) + 1
            selected.append(c)
        return selected, {
            "passages": len(selected), "tokens": used, "budget": cfg.context_token_budget,
            "dropped_duplicates": dropped_dupe, "dropped_budget": dropped_budget, "dropped_unauthorized": dropped_acl,
            "documents": len({c.document_id for c in selected}),
        }

"""Ingestion failure recovery, index rebuilds and the main API flows."""
import io
import uuid

from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import DocumentChunk
from tests.conftest import HANDBOOK_MD, SECURITY_MD, upload


def test_register_login_me_logout(app, make_user):
    from fastapi.testclient import TestClient

    c, user, ws = make_user("Lena Login")
    me = c.get("/api/auth/me").json()
    assert me["email"] == user["email"] and me["workspaces"][0]["role"] == "owner"
    fresh = TestClient(app)
    r = fresh.post("/api/auth/login", json={"email": user["email"], "password": "correct-horse-battery"})
    assert r.status_code == 200 and fresh.get("/api/auth/me").status_code == 200
    assert fresh.post("/api/auth/logout").status_code == 204
    r = fresh.post("/api/auth/register", json={"email": user["email"], "name": "Dup", "password": "correct-horse-battery"})
    assert r.status_code == 409
    assert fresh.post("/api/auth/register", json={"email": "bad", "name": "x", "password": "correct-horse-battery"}).status_code == 422


def test_create_second_workspace(make_user):
    c, _, _ = make_user("Will Workspace")
    r = c.post("/api/workspaces", json={"name": "Research"})
    assert r.status_code == 201
    assert len(c.get("/api/auth/me").json()["workspaces"]) == 2


def test_ingestion_failure_and_retry_without_duplicates(make_user, monkeypatch):
    c, _, _ = make_user("Rory Retry")
    import app.ingestion.pipeline as pl

    real = pl.get_embedder
    calls = {"n": 0}

    def flaky(provider, model):
        calls["n"] += 1
        if calls["n"] == 1:
            raise ConnectionError("embedding provider timeout")
        return real(provider, model)

    monkeypatch.setattr(pl, "get_embedder", flaky)
    doc = upload(c, "security.md", SECURITY_MD).json()["data"][0]
    d = c.get(f"/api/documents/{doc['id']}").json()
    assert d["status"] == "failed" and "embedding provider timeout" in d["error"]
    assert d["jobs"][0]["status"] == "failed" and d["jobs"][0]["stage"] == "chunk"
    assert c.post(f"/api/documents/{doc['id']}/reindex").status_code == 200  # reindex also allowed
    d = c.get(f"/api/documents/{doc['id']}").json()
    assert d["status"] == "indexed" and d["jobs"][0]["attempt"] == 2
    stages = [s["stage"] for s in d["jobs"][0]["stage_log"]]
    assert stages[:3] == ["upload", "extract", "normalize"] and stages[-1] == "complete"
    # Retrying an already indexed document via /retry is rejected; reindexing twice never duplicates chunks.
    assert c.post(f"/api/documents/{doc['id']}/retry").status_code == 409
    c.post(f"/api/documents/{doc['id']}/reindex")
    db = SessionLocal()
    n = db.execute(select(func.count()).where(DocumentChunk.document_id == uuid.UUID(doc["id"]))).scalar()
    ordinals = db.execute(select(func.count(func.distinct(DocumentChunk.ordinal))).where(DocumentChunk.document_id == uuid.UUID(doc["id"]))).scalar()
    db.close()
    assert n == ordinals == d["chunk_count"]


def test_corrupt_pdf_fails_extraction_and_is_reported(make_user):
    c, _, _ = make_user("Pat PDF")
    doc = upload(c, "broken.pdf", b"%PDF-1.7\n garbage that is not a pdf").json()["data"][0]
    d = c.get(f"/api/documents/{doc['id']}").json()
    assert d["status"] == "failed" and d["jobs"][0]["stage"] == "extract"
    src = c.get("/api/sources").json()["data"][0]
    assert src["failed_count"] == 1 and src["status"] == "error"
    assert c.get("/api/notifications").json()[0]["title"] == "Ingestion failed"


def test_document_detail_chunks_and_pdf_pages(make_user):
    from tests.test_extractors import make_pdf

    c, _, _ = make_user("Dora Detail")
    doc = upload(c, "report.pdf", make_pdf(["Revenue grew strongly in the first quarter.", "Headcount reached 240 employees."])).json()["data"][0]
    d = c.get(f"/api/documents/{doc['id']}").json()
    assert d["status"] == "indexed" and d["page_count"] == 2
    assert d["index_status"][0]["chunks"] == d["index_status"][0]["embeddings"] >= 1
    chunks = c.get(f"/api/documents/{doc['id']}/chunks").json()
    assert chunks["meta"]["total"] == d["chunk_count"]
    assert chunks["data"][0]["page_start"] == 1 and chunks["data"][-1]["page_end"] == 2


def test_pipeline_with_new_chunking_requires_explicit_reindex(make_user):
    c, _, _ = make_user("Ian Index")
    upload(c, "handbook.md", HANDBOOK_MD)
    spec = {"chunk_size": 120, "chunk_overlap": 20, "embedding_provider": "hash", "embedding_model": "feature-hash-v1"}
    imp = c.post("/api/pipelines/impact", json={"index": spec}).json()
    assert imp["requires_reindex"] is True and imp["documents_affected"] == 1
    r = c.post("/api/pipelines", json={"name": "Small chunks", "index": spec, "config": {}})
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["index"]["status"] == "pending" and not p["usable"]
    blocked = c.post("/api/search", json={"query": "vacation", "pipeline_id": p["id"]})
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "index_not_ready"
    assert c.post(f"/api/indexes/{p['index']['id']}/build").status_code == 200
    idx = next(i for i in c.get("/api/indexes").json()["data"] if i["id"] == p["index"]["id"])
    assert idx["status"] == "ready" and idx["chunk_count"] >= 1
    assert c.post("/api/search", json={"query": "vacation", "pipeline_id": p["id"]}).status_code == 200
    # Unconfigured providers are rejected rather than silently failing later.
    bad = c.post("/api/pipelines", json={"name": "LLM", "index": spec, "config": {"generation_provider": "openai", "generation_model": "gpt-4.1-mini"}})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "provider_not_configured"


def test_evaluation_dataset_run_and_compare(make_user):
    c, _, _ = make_user("Eve Eval")
    h = upload(c, "handbook.md", HANDBOOK_MD).json()["data"][0]
    s = upload(c, "security.md", SECURITY_MD).json()["data"][0]
    cases = [
        {"question": "How many weeks of parental leave do primary caregivers get?", "relevant_documents": [{"document_id": h["id"], "grade": 3}],
         "evidence": ["Primary caregivers receive 16 weeks of fully paid parental leave."], "category": "exact"},
        {"question": "Must laptops use disk encryption?", "relevant_documents": [{"document_id": s["id"], "grade": 3}], "category": "semantic"},
        {"question": "What is the office Wi-Fi password?", "expected_behavior": "abstain", "category": "no_evidence"},
    ]
    r = c.post("/api/evaluations/datasets", json={"name": "Mini", "cases": cases})
    assert r.status_code == 201, r.text
    ds = r.json()["id"]
    bad = c.post("/api/evaluations/datasets", json={"name": "Bad", "cases": [{"question": "unlabelled?", "category": "exact"}]})
    assert bad.status_code == 422
    pid = c.get("/api/pipelines").json()["data"][0]["id"]
    run_a = c.post("/api/evaluations/run", json={"dataset_id": ds, "pipeline_id": pid}).json()["id"]
    run = c.get(f"/api/evaluations/runs/{run_a}").json()
    assert run["status"] == "completed" and run["case_count"] == 3 and len(run["results"]) == 3
    m = run["metrics"]
    for key in ("hit@5", "recall@5", "precision@5", "mrr@10", "ndcg@10"):
        assert 0.0 <= m["retrieval"][key] <= 1.0
    assert m["answerable_cases"] == 2 and m["abstain_cases"] == 1
    assert m["model_judged"] is None  # no judge configured → not fabricated
    assert m["operational"]["latency_p95_ms"] >= m["operational"]["latency_p50_ms"] > 0
    run_b = c.post("/api/evaluations/run", json={"dataset_id": ds, "pipeline_id": pid}).json()["id"]
    cmp = c.get(f"/api/evaluations/compare?a={run_a}&b={run_b}").json()
    assert len(cmp["cases"]) == 3 and sum(cmp["summary"].values()) == 3
    # Cannot escalate privileges for a run; can drop them.
    assert c.post("/api/evaluations/run", json={"dataset_id": ds, "pipeline_id": pid, "run_as_role": "viewer"}).status_code == 202


def test_dataset_upload_csv_with_title_references(make_user):
    c, _, _ = make_user("Cara CSV")
    upload(c, "handbook.md", HANDBOOK_MD)
    title = c.get("/api/documents").json()["data"][0]["title"]
    csv_bytes = f"question,relevant_document_ids,category\nHow much vacation?,{title},exact\n".encode()
    r = c.post("/api/evaluations/datasets/upload", files={"file": ("golden.csv", io.BytesIO(csv_bytes))})
    assert r.status_code == 201, r.text
    assert r.json()["case_count"] == 1


def test_experiment_runs_all_arms(make_user):
    c, _, _ = make_user("Ezra Experiment")
    h = upload(c, "handbook.md", HANDBOOK_MD).json()["data"][0]
    ds = c.post("/api/evaluations/datasets", json={"name": "E", "cases": [
        {"question": "parental leave weeks", "relevant_documents": [{"document_id": h["id"]}]}]}).json()["id"]
    base = c.get("/api/pipelines").json()["data"][0]
    spec = {k: base["index"][k] for k in ("chunk_size", "chunk_overlap", "embedding_provider", "embedding_model")}
    dense = c.post("/api/pipelines", json={"name": "Dense", "index": spec, "config": {"sparse_enabled": False}}).json()
    r = c.post("/api/experiments", json={"name": "Hybrid vs dense", "dataset_id": ds,
                                         "arms": [{"label": "A", "pipeline_id": dense["id"]}, {"label": "B", "pipeline_id": base["id"]}]})
    assert r.status_code == 201, r.text
    e = c.get(f"/api/experiments/{r.json()['id']}").json()
    assert e["status"] == "completed" and [x["arm_label"] for x in e["runs"]] == ["A", "B"]
    assert all(x["status"] == "completed" for x in e["runs"])


def test_overview_and_observability_use_real_data(make_user):
    c, _, _ = make_user("Owen Overview")
    empty = c.get("/api/overview").json()
    assert empty["kpis"]["documents_indexed"] == 0 and empty["kpis"]["search_requests"] == 0
    upload(c, "handbook.md", HANDBOOK_MD)
    c.post("/api/search", json={"query": "vacation days"})
    ov = c.get("/api/overview").json()
    assert ov["kpis"]["documents_indexed"] == 1 and ov["kpis"]["search_requests"] == 1 and ov["kpis"]["chunks"] >= 1
    assert ov["kpis"]["avg_latency_ms"] > 0
    obs = c.get("/api/observability/summary").json()
    assert obs["traces"]["total"] >= 2  # one ingestion + one search
    assert any(s["name"] == "retrieve.sparse" for s in obs["stages"])
    traces = c.get("/api/observability/traces").json()["data"]
    detail = c.get(f"/api/observability/traces/{traces[0]['trace_id']}").json()
    assert detail["spans"]


def test_url_source_rejects_private_addresses(make_user):
    c, _, _ = make_user("Uri Url")
    r = c.post("/api/sources", json={"name": "Internal", "source_type": "url", "url": "http://127.0.0.1:8000/"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "url_fetch_failed"
    r = c.post("/api/sources", json={"name": "Drive", "source_type": "google_drive"})
    assert r.status_code == 201 and r.json()["status"] == "unconfigured"


def test_removing_unused_pipeline_drops_its_unbuilt_index_but_used_ones_are_archived(make_user):
    c, _, _ = make_user("Rita Remove")
    upload(c, "handbook.md", HANDBOOK_MD)
    spec = {"chunk_size": 140, "chunk_overlap": 20, "embedding_provider": "hash", "embedding_model": "feature-hash-v1"}
    draft = c.post("/api/pipelines", json={"name": "Draft", "index": spec, "config": {}}).json()
    assert c.delete(f"/api/pipelines/{draft['id']}").status_code == 204
    assert c.get(f"/api/pipelines/{draft['id']}").status_code == 404
    assert draft["index"]["id"] not in {i["id"] for i in c.get("/api/indexes").json()["data"]}

    # A pipeline with search history is archived, not deleted, so history keeps its reference.
    base = c.get("/api/pipelines").json()["data"][0]
    same_index = {k: base["index"][k] for k in ("chunk_size", "chunk_overlap", "embedding_provider", "embedding_model")}
    used = c.post("/api/pipelines", json={"name": "Used", "index": same_index, "config": {}}).json()
    assert c.post("/api/search", json={"query": "vacation", "pipeline_id": used["id"]}).status_code == 200
    assert c.delete(f"/api/pipelines/{used['id']}").status_code == 204
    assert used["id"] not in {p["id"] for p in c.get("/api/pipelines").json()["data"]}
    import uuid

    from app.db import SessionLocal
    from app.models import RetrievalPipeline
    with SessionLocal() as db:
        row = db.get(RetrievalPipeline, uuid.UUID(used["id"]))
        assert row is not None and row.archived is True

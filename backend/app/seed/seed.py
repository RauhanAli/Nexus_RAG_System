"""Seed the Meridian Technologies demo workspace.

    python -m app.seed.seed            # create if missing
    python -m app.seed.seed --if-empty # no-op when the demo workspace exists
    python -m app.seed.seed --reset    # drop and recreate the demo workspace

Everything is produced by the real pipeline: documents are rendered to real files and
ingested, and evaluation metrics come from actually running the labelled dataset.
"""
from __future__ import annotations

import argparse
import sys
import time

from sqlalchemy import select

from app.config import get_settings
from app.core.audit import audit
from app.core.security import hash_password
from app.db import SessionLocal, session_scope
from app.evaluation.runner import execute_experiment, execute_run
from app.ingestion.indexes import find_or_create_index
from app.ingestion.pipeline import run_ingestion_job
from app.models import (
    Document,
    DocumentPermission,
    EvaluationCase,
    EvaluationDataset,
    EvaluationRun,
    Experiment,
    KnowledgeSource,
    User,
    Workspace,
    WorkspaceMembership,
)
from app.retrieval.config import PipelineConfig
from app.seed.corpus import DEMO_NOTICE, documents, render
from app.seed.dataset import CASES
from app.services.documents import create_document
from app.services.workspaces import create_pipeline, create_workspace

DEMO_WS = "Meridian Technologies (Demo)"
PERSONAS = [
    ("ava.chen@meridian.example", "Ava Chen", "owner"),
    ("leo.park@meridian.example", "Leo Park", "member"),
    ("maya.ross@meridian.example", "Maya Ross", "viewer"),
]
RERANK = dict(rerank_provider="local", rerank_model="Xenova/ms-marco-MiniLM-L-6-v2")


def log(msg: str) -> None:
    print(f"[seed] {msg}", flush=True)


def reset() -> None:
    with session_scope() as db:
        for ws in db.execute(select(Workspace).where(Workspace.is_demo.is_(True))).scalars():
            db.delete(ws)
        for email, _, _ in PERSONAS:
            if u := db.execute(select(User).where(User.email == email)).scalar_one_or_none():
                db.delete(u)
    log("removed existing demo workspace")


def seed() -> None:
    from app.api.auth import DEMO_PASSWORD

    t0 = time.time()
    with session_scope() as db:
        users = {}
        for email, name, role in PERSONAS:
            u = User(email=email, name=name, password_hash=hash_password(DEMO_PASSWORD), is_demo=True)
            db.add(u)
            db.flush()
            users[role] = u
        ws = create_workspace(db, DEMO_WS, users["owner"].id, is_demo=True)
        ws.settings = {"demo_notice": DEMO_NOTICE}
        for role in ("member", "viewer"):
            db.add(WorkspaceMembership(workspace_id=ws.id, user_id=users[role].id, role=role))
        ws_id, owner_id = ws.id, users["owner"].id

        sources = {}
        for doc in documents():
            if doc.source not in sources:
                s = KnowledgeSource(workspace_id=ws_id, name=doc.source, source_type="upload", status="active", created_by=owner_id)
                db.add(s)
                db.flush()
                sources[doc.source] = s
        # Honest connector placeholders: visible, but clearly unconfigured.
        db.add(KnowledgeSource(workspace_id=ws_id, name="Confluence — Engineering Space", source_type="confluence", status="unconfigured",
                               last_error="Confluence connector is not implemented in this build.", created_by=owner_id))
        db.add(KnowledgeSource(workspace_id=ws_id, name="Google Drive — Finance", source_type="google_drive", status="unconfigured",
                               last_error="Google Drive connector is not implemented in this build.", created_by=owner_id))

        jobs, keys = [], {}
        for doc in documents():
            d, job = create_document(
                db, workspace_id=ws_id, source=sources[doc.source], filename=doc.filename, data=render(doc), user_id=owner_id,
                title=doc.title, visibility="restricted" if doc.restricted_min_role else "workspace",
                metadata={**doc.metadata, "demo": True, "demo_key": doc.key},
            )
            if doc.restricted_min_role:
                db.add(DocumentPermission(document_id=d.id, min_role=doc.restricted_min_role, granted_by=owner_id))
            jobs.append(job.id)
            keys[doc.key] = d.id
            audit(db, "document.uploaded", workspace_id=ws_id, user_id=owner_id, target_type="document", target_id=d.id,
                  details={"filename": doc.filename, "via": "demo seed"})
        audit(db, "workspace.created", workspace_id=ws_id, user_id=owner_id, target_type="workspace", target_id=ws_id, details={"via": "demo seed"})
    log(f"created workspace, users and {len(jobs)} documents")

    for jid in jobs:
        run_ingestion_job(jid)
    with session_scope() as db:
        failed = db.execute(select(Document.title, Document.error).where(Document.workspace_id == ws_id, Document.status != "indexed")).all()
    if failed:
        log(f"WARNING: {len(failed)} documents failed: {failed}")
    log(f"ingested documents in {time.time() - t0:.1f}s")

    with session_scope() as db:
        from app.models import RetrievalPipeline

        default = db.execute(select(RetrievalPipeline).where(RetrievalPipeline.workspace_id == ws_id, RetrievalPipeline.is_default.is_(True))).scalar_one()
        idx = default.index_id
        p_dense = create_pipeline(db, ws_id, "Dense only", idx, PipelineConfig(sparse_enabled=False),
                                  description="Baseline: pgvector cosine search with bge-small embeddings.", user_id=owner_id)
        p_bm25 = create_pipeline(db, ws_id, "BM25 only", idx, PipelineConfig(dense_enabled=False),
                                 description="Baseline: Okapi BM25 over PostgreSQL full-text search.", user_id=owner_id)
        p_hybrid = create_pipeline(db, ws_id, "Hybrid RRF", idx, PipelineConfig(),
                                   description="Dense + BM25 fused with Reciprocal Rank Fusion (k=60), no reranker.", user_id=owner_id)
        small_idx, _ = find_or_create_index(db, ws_id, chunk_size=200, chunk_overlap=30, embedding_provider="local",
                                            embedding_model="BAAI/bge-small-en-v1.5", created_by=owner_id)
        p_small = create_pipeline(db, ws_id, "Hybrid + Rerank · 200-token chunks", small_idx.id, PipelineConfig(**RERANK),
                                  description="Same as default but on an index with 200-token chunks.", user_id=owner_id)
        from app.models import IngestionJob

        build = IngestionJob(workspace_id=ws_id, index_id=small_idx.id, kind="build_index", stage="index", created_by=owner_id)
        db.add(build)
        db.flush()
        build_id = build.id
        for p in (p_dense, p_bm25, p_hybrid, p_small):
            audit(db, "pipeline.created", workspace_id=ws_id, user_id=owner_id, target_type="pipeline", target_id=p.id,
                  details={"name": p.name, "via": "demo seed"})
        audit(db, "index.build_started", workspace_id=ws_id, user_id=owner_id, target_type="index", target_id=small_idx.id, details={"via": "demo seed"})
        arms = [("A", p_dense.id), ("B", p_bm25.id), ("C", p_hybrid.id), ("D", default.id), ("E", p_small.id)]

        ds = EvaluationDataset(workspace_id=ws_id, name="Meridian golden set v1", is_demo=True, created_by=owner_id,
                               description="34 hand-labelled questions covering exact, semantic, multi-document, conflicting, "
                                           "outdated, permission-restricted and unanswerable queries. Demonstration data.")
        db.add(ds)
        db.flush()
        for c in CASES:
            db.add(EvaluationCase(
                dataset_id=ds.id, question=c["question"], reference_answer=c.get("reference", ""),
                relevant_documents=[{"document_id": str(keys[k]), "grade": g} for k, g in c.get("relevant", {}).items()],
                evidence=c.get("evidence", []), category=c["category"], expected_behavior=c.get("expected", "answer"),
                access_role=c.get("access_role"), notes=c.get("notes", "")))
        ds_id = ds.id
    run_ingestion_job(build_id)
    log("built 200-token index")

    with session_scope() as db:
        from app.models import PipelineVersion, RetrievalPipeline

        exp = Experiment(workspace_id=ws_id, dataset_id=ds_id, created_by=owner_id, status="running",
                         name="Does hybrid retrieval + reranking beat dense-only?",
                         hypothesis="Adding BM25 via RRF should help exact-match queries (IDs, numbers, product names) that dense "
                                    "embeddings blur, and a cross-encoder reranker should lift MRR by reordering the fused list. "
                                    "Smaller chunks may raise precision but split evidence across chunks.",
                         arms=[{"label": lbl, "pipeline_id": str(pid), "version": 1} for lbl, pid in arms])
        db.add(exp)
        db.flush()
        for lbl, pid in arms:
            p = db.get(RetrievalPipeline, pid)
            v = db.execute(select(PipelineVersion).where(PipelineVersion.pipeline_id == pid, PipelineVersion.version == 1)).scalar_one()
            db.add(EvaluationRun(workspace_id=ws_id, dataset_id=ds_id, pipeline_id=pid, pipeline_version=1, experiment_id=exp.id, arm_label=lbl,
                                 config_snapshot=v.config | {"_index": {"id": str(p.index_id), "name": p.index.name, "chunk_size": p.index.chunk_size,
                                                                        "chunk_overlap": p.index.chunk_overlap, "embedding_model": p.index.embedding_model}},
                                 run_as_role="owner", generate_answers=True, status="queued", created_by=owner_id))
        # A second run of the default pipeline as a *member*: demonstrates permission-aware evaluation.
        v = db.execute(select(PipelineVersion).where(PipelineVersion.pipeline_id == default.id, PipelineVersion.version == 1)).scalar_one()
        member_run = EvaluationRun(workspace_id=ws_id, dataset_id=ds_id, pipeline_id=default.id, pipeline_version=1, run_as_role="member",
                                   config_snapshot=v.config | {"_index": {"id": str(default.index_id), "name": default.index.name,
                                                                          "chunk_size": default.index.chunk_size, "chunk_overlap": default.index.chunk_overlap,
                                                                          "embedding_model": default.index.embedding_model}},
                                   generate_answers=True, status="queued", created_by=owner_id)
        db.add(member_run)
        db.flush()
        audit(db, "experiment.created", workspace_id=ws_id, user_id=owner_id, target_type="experiment", target_id=exp.id,
              details={"arms": len(arms), "via": "demo seed"})
        exp_id, member_run_id = exp.id, member_run.id
    execute_experiment(exp_id)
    execute_run(member_run_id)
    log(f"ran experiment (5 arms) and member-role evaluation; total {time.time() - t0:.1f}s")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--if-empty", action="store_true")
    ap.add_argument("--reset", action="store_true")
    args = ap.parse_args()
    if not get_settings().demo_mode and not args.reset:
        log("DEMO_MODE is false — skipping")
        return
    import app.config

    app.config.get_settings().task_mode = "sync"
    db = SessionLocal()
    exists = db.execute(select(Workspace).where(Workspace.is_demo.is_(True))).scalars().first() is not None
    db.close()
    if exists and args.if_empty:
        log("demo workspace already exists — nothing to do")
        return
    if exists or args.reset:
        reset()
    seed()


if __name__ == "__main__":
    sys.exit(main())

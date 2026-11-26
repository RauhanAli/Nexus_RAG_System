from datetime import UTC, datetime, timedelta

from fastapi import APIRouter
from sqlalchemy import func, select

from app.core.access import document_access_clause
from app.core.deps import Viewer, WorkspaceContext
from app.models import (
    AuditEvent,
    Document,
    DocumentChunk,
    EvaluationRun,
    IngestionJob,
    KnowledgeIndex,
    KnowledgeSource,
    RetrievalRequest,
    User,
)

router = APIRouter(prefix="/api/overview", tags=["overview"])
LAT_BUCKETS = [0, 50, 100, 250, 500, 1000, 2500, 5000, 10000]


@router.get("")
def overview(days: int = 30, ctx: WorkspaceContext = Viewer):
    db, ws = ctx.db, ctx.workspace_id
    since = datetime.now(UTC) - timedelta(days=days)
    acl = document_access_clause(ctx.access)
    default_index = db.execute(select(KnowledgeIndex.id).where(KnowledgeIndex.workspace_id == ws, KnowledgeIndex.is_default.is_(True))).scalar()

    docs = db.execute(select(func.count()).select_from(Document).where(acl, Document.status == "indexed")).scalar_one()
    chunks = db.execute(select(func.count()).select_from(DocumentChunk).join(Document).where(acl, DocumentChunk.index_id == default_index)).scalar_one()
    sources = db.execute(select(func.count()).where(KnowledgeSource.workspace_id == ws, KnowledgeSource.status != "unconfigured")).scalar_one()
    jobs = dict(db.execute(select(IngestionJob.status, func.count()).where(IngestionJob.workspace_id == ws).group_by(IngestionJob.status)).all())
    search_q = select(RetrievalRequest).where(RetrievalRequest.workspace_id == ws, RetrievalRequest.origin != "evaluation")
    searches = db.execute(select(func.count()).select_from(search_q.subquery())).scalar_one()
    eval_searches = db.execute(select(func.count()).where(RetrievalRequest.workspace_id == ws, RetrievalRequest.origin == "evaluation")).scalar_one()
    lat = db.execute(select(func.avg(RetrievalRequest.latency_ms), func.percentile_cont(0.95).within_group(RetrievalRequest.latency_ms))
                     .where(RetrievalRequest.workspace_id == ws)).one()
    last_indexed = db.execute(select(func.max(Document.indexed_at)).where(Document.workspace_id == ws)).scalar()

    day = func.date_trunc("day", IngestionJob.created_at)
    ingest_series = db.execute(select(day, func.count().filter(IngestionJob.status == "succeeded"), func.count().filter(IngestionJob.status == "failed"))
                               .where(IngestionJob.workspace_id == ws, IngestionJob.created_at >= since).group_by(day).order_by(day)).all()
    sday = func.date_trunc("day", RetrievalRequest.created_at)
    search_series = db.execute(select(sday, func.count().filter(RetrievalRequest.origin != "evaluation"), func.count().filter(RetrievalRequest.origin == "evaluation"))
                               .where(RetrievalRequest.workspace_id == ws, RetrievalRequest.created_at >= since).group_by(sday).order_by(sday)).all()
    lats = [x for (x,) in db.execute(select(RetrievalRequest.latency_ms).where(RetrievalRequest.workspace_id == ws, RetrievalRequest.created_at >= since)).all()]
    hist = []
    for lo, hi in zip(LAT_BUCKETS, LAT_BUCKETS[1:] + [None]):
        hist.append({"bucket": f"{lo}–{hi} ms" if hi else f"≥{lo} ms", "count": sum(1 for v in lats if v >= lo and (hi is None or v < hi))})
    by_type = db.execute(select(Document.source_type, func.count()).where(acl).group_by(Document.source_type).order_by(func.count().desc())).all()
    recent = db.execute(select(AuditEvent, User.name).outerjoin(User, User.id == AuditEvent.user_id).where(AuditEvent.workspace_id == ws)
                        .order_by(AuditEvent.created_at.desc()).limit(12)).all()
    last_eval = db.execute(select(EvaluationRun).where(EvaluationRun.workspace_id == ws, EvaluationRun.status == "completed")
                           .order_by(EvaluationRun.finished_at.desc()).limit(1)).scalar()
    return {
        "is_demo_workspace": ctx.workspace.is_demo,
        "kpis": {
            "documents_indexed": docs, "chunks": chunks, "active_sources": sources,
            "ingestion_succeeded": jobs.get("succeeded", 0), "ingestion_failed": jobs.get("failed", 0),
            "ingestion_in_progress": jobs.get("queued", 0) + jobs.get("running", 0),
            "search_requests": searches, "evaluation_queries": eval_searches,
            "avg_latency_ms": lat[0], "p95_latency_ms": lat[1], "last_indexed_at": last_indexed,
        },
        "ingestion_series": [{"date": d.date().isoformat(), "succeeded": s, "failed": f} for d, s, f in ingest_series],
        "search_series": [{"date": d.date().isoformat(), "interactive": i, "evaluation": e} for d, i, e in search_series],
        "latency_histogram": hist,
        "documents_by_type": [{"type": t, "count": c} for t, c in by_type],
        "ingestion_status": [{"status": k, "count": v} for k, v in sorted(jobs.items())],
        "recent_activity": [{"id": e.id, "action": e.action, "actor": n, "target_type": e.target_type, "target_id": e.target_id,
                             "details": e.details, "created_at": e.created_at} for e, n in recent],
        "latest_evaluation": {"id": last_eval.id, "finished_at": last_eval.finished_at,
                              "hit@5": (last_eval.metrics.get("retrieval") or {}).get("hit@5"),
                              "mrr@10": (last_eval.metrics.get("retrieval") or {}).get("mrr@10")} if last_eval else None,
    }

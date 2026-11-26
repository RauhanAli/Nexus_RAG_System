from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import Float, and_, cast, func, select, text

from app.api.common import PageParams, page_params, paginate
from app.api.search import span_out
from app.core.access import document_access_clause
from app.core.deps import Viewer, WorkspaceContext
from app.core.errors import NotFound
from app.models import Document, IngestionJob, RetrievalRequest, TraceSpan
from app.services.visibility import hidden_ingestion_traces, job_visible, request_visible

router = APIRouter(prefix="/api/observability", tags=["observability"])


def _since(hours: int) -> datetime:
    return datetime.now(UTC) - timedelta(hours=hours)


@router.get("/traces")
def traces(name: str | None = None, status: str | None = None, hours: int = 168, p: PageParams = Depends(page_params), ctx: WorkspaceContext = Viewer):
    """Root spans (one per trace). Admins see all; others see traces from their own requests plus ingestion."""
    stmt = select(TraceSpan).where(TraceSpan.workspace_id == ctx.workspace_id, TraceSpan.parent_span_id.is_(None),
                                   TraceSpan.start_time >= _since(hours))
    if name:
        stmt = stmt.where(TraceSpan.name == name)
    if status:
        stmt = stmt.where(TraceSpan.status == status)
    if not ctx.access.at_least("admin"):
        own = select(RetrievalRequest.trace_id).where(RetrievalRequest.workspace_id == ctx.workspace_id, RetrievalRequest.user_id == ctx.user.id)
        stmt = stmt.where((TraceSpan.name != "search.request") | TraceSpan.trace_id.in_(own))
        stmt = stmt.where(TraceSpan.trace_id.not_in(hidden_ingestion_traces(ctx.access)))
    stmt = stmt.order_by(TraceSpan.start_time.desc())
    counts = {}

    def ser(s: TraceSpan) -> dict:
        return {"trace_id": s.trace_id, "name": s.name, "status": s.status, "status_message": s.status_message, "start_time": s.start_time,
                "duration_ms": s.duration_ms, "attributes": s.attributes, "span_count": counts.get(s.trace_id)}

    page = paginate(ctx.db, stmt, p, ser)
    ids = [t["trace_id"] for t in page["data"]]
    if ids:
        counts.update(dict(ctx.db.execute(select(TraceSpan.trace_id, func.count()).where(TraceSpan.trace_id.in_(ids)).group_by(TraceSpan.trace_id)).all()))
        for t in page["data"]:
            t["span_count"] = counts.get(t["trace_id"])
    return page


@router.get("/traces/{trace_id}")
def trace_detail(trace_id: str, ctx: WorkspaceContext = Viewer):
    spans = list(ctx.db.execute(select(TraceSpan).where(TraceSpan.trace_id == trace_id, TraceSpan.workspace_id == ctx.workspace_id)
                                .order_by(TraceSpan.start_time)).scalars())
    if not spans:
        raise NotFound("Trace not found")
    req = ctx.db.execute(select(RetrievalRequest).where(RetrievalRequest.trace_id == trace_id, RetrievalRequest.workspace_id == ctx.workspace_id)).scalar_one_or_none()
    if req and not request_visible(ctx.db, ctx.access, req):
        raise NotFound("Trace not found")
    job = ctx.db.execute(select(IngestionJob).where(IngestionJob.trace_id == trace_id, IngestionJob.workspace_id == ctx.workspace_id)).scalar_one_or_none()
    if job and not job_visible(ctx.db, ctx.access, job):
        raise NotFound("Trace not found")
    return {
        "trace_id": trace_id, "spans": [span_out(s) for s in spans],
        "request": {"id": req.id, "query": req.query, "rewritten_query": req.rewritten_query, "origin": req.origin, "latency_ms": req.latency_ms,
                    "retrieved_chunk_ids": [r["chunk_id"] for r in req.results if r.get("in_context")],
                    "answer": req.answer, "usage": {"prompt_tokens": req.prompt_tokens, "completion_tokens": req.completion_tokens,
                                                    "embedding_tokens": req.embedding_tokens, "estimated_cost_usd": req.estimated_cost_usd},
                    "stages": req.stage_timings.get("stages")} if req else None,
        "ingestion_job": {"id": job.id, "document_id": job.document_id, "kind": job.kind, "status": job.status, "error": job.error,
                          "stage_log": job.stage_log} if job else None,
    }


@router.get("/summary")
def summary(hours: int = 168, ctx: WorkspaceContext = Viewer):
    since = _since(hours)
    ws = ctx.workspace_id
    stage_stats = ctx.db.execute(
        select(TraceSpan.name, func.count(), func.avg(TraceSpan.duration_ms),
               func.percentile_cont(0.95).within_group(TraceSpan.duration_ms), func.count().filter(TraceSpan.status == "error"))
        .where(TraceSpan.workspace_id == ws, TraceSpan.start_time >= since).group_by(TraceSpan.name).order_by(TraceSpan.name)
    ).all()
    req = ctx.db.execute(
        select(RetrievalRequest.origin, func.count(), func.avg(RetrievalRequest.latency_ms),
               func.percentile_cont(0.95).within_group(RetrievalRequest.latency_ms),
               func.sum(RetrievalRequest.prompt_tokens), func.sum(RetrievalRequest.completion_tokens),
               func.sum(RetrievalRequest.embedding_tokens), func.sum(RetrievalRequest.estimated_cost_usd),
               func.count().filter(RetrievalRequest.status != "succeeded"))
        .where(RetrievalRequest.workspace_id == ws, RetrievalRequest.created_at >= since).group_by(RetrievalRequest.origin)
    ).all()
    providers = ctx.db.execute(
        select(TraceSpan.attributes["provider"].astext, TraceSpan.attributes["model"].astext, TraceSpan.name, func.count(),
               func.avg(TraceSpan.duration_ms), func.sum(cast(TraceSpan.attributes["gen_ai.usage.input_tokens"].astext, Float)),
               func.sum(cast(TraceSpan.attributes["gen_ai.usage.output_tokens"].astext, Float)))
        .where(TraceSpan.workspace_id == ws, TraceSpan.start_time >= since,
               TraceSpan.name.in_(["generate.answer", "query.embed", "retrieve.rerank", "ingest.embed"]))
        .group_by(text("1"), text("2"), text("3"))
    ).all()
    jobs = dict(ctx.db.execute(select(IngestionJob.status, func.count()).where(IngestionJob.workspace_id == ws, IngestionJob.created_at >= since)
                               .group_by(IngestionJob.status)).all())
    failed_jobs = ctx.db.execute(select(IngestionJob).outerjoin(Document, Document.id == IngestionJob.document_id)
                                 .where(IngestionJob.workspace_id == ws, IngestionJob.status == "failed",
                                        IngestionJob.document_id.is_(None) | document_access_clause(ctx.access))
                                 .order_by(IngestionJob.created_at.desc()).limit(20)).scalars()
    roots = ctx.db.execute(select(func.count(), func.count().filter(TraceSpan.status == "error")).where(
        and_(TraceSpan.workspace_id == ws, TraceSpan.parent_span_id.is_(None), TraceSpan.start_time >= since))).one()
    return {
        "window_hours": hours,
        "traces": {"total": roots[0], "errors": roots[1], "error_rate": (roots[1] / roots[0]) if roots[0] else None},
        "stages": [{"name": n, "count": c, "avg_ms": a, "p95_ms": p, "errors": e} for n, c, a, p, e in stage_stats],
        "requests": [{"origin": o, "count": c, "avg_ms": a, "p95_ms": p, "prompt_tokens": int(pt or 0), "completion_tokens": int(ct or 0),
                      "embedding_tokens": int(et or 0), "estimated_cost_usd": float(cost or 0), "errors": err} for o, c, a, p, pt, ct, et, cost, err in req],
        "providers": [{"provider": pv, "model": m, "operation": n, "calls": c, "avg_ms": a, "input_tokens": int(i or 0), "output_tokens": int(o or 0)}
                      for pv, m, n, c, a, i, o in providers],
        "ingestion": {"by_status": jobs, "recent_failures": [{"id": j.id, "document_id": j.document_id, "kind": j.kind, "stage": j.stage, "error": j.error,
                                                              "attempt": j.attempt, "created_at": j.created_at, "trace_id": j.trace_id} for j in failed_jobs]},
    }

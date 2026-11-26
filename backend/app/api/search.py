import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.common import PageParams, page_params, paginate
from app.core.deps import Viewer, WorkspaceContext
from app.core.errors import NotFound
from app.models import EvaluationCase, EvaluationDataset, RetrievalPipeline, RetrievalRequest, TraceSpan
from app.retrieval.filters import SearchFilters
from app.services.pipelines import get_pipeline, resolve_config
from app.services.search import run_search
from app.services.visibility import request_visible

router = APIRouter(prefix="/api/search", tags=["search"])


class SearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    pipeline_id: uuid.UUID | None = None
    filters: SearchFilters | None = None
    generate: bool = True


def request_out(r: RetrievalRequest, pipeline_name: str | None = None) -> dict:
    return {
        "id": r.id, "query": r.query, "normalized_query": r.normalized_query, "rewritten_query": r.rewritten_query,
        "filters": r.filters, "pipeline_id": r.pipeline_id, "pipeline_name": pipeline_name, "pipeline_version": r.pipeline_version,
        "trace_id": r.trace_id, "status": r.status, "answer": r.answer, "results": r.results, "stage_timings": r.stage_timings,
        "latency_ms": r.latency_ms, "usage": {"prompt_tokens": r.prompt_tokens, "completion_tokens": r.completion_tokens,
                                              "embedding_tokens": r.embedding_tokens, "estimated_cost_usd": r.estimated_cost_usd},
        "feedback": r.feedback, "origin": r.origin, "created_at": r.created_at,
    }


@router.post("")
def search(body: SearchIn, ctx: WorkspaceContext = Viewer):
    pipeline = get_pipeline(ctx.db, ctx.workspace_id, body.pipeline_id)
    cfg, version = resolve_config(ctx.db, pipeline)
    ex = run_search(ctx.db, ctx.access, pipeline, version, cfg, body.query, body.filters, generate_answer=body.generate, origin="playground")
    return request_out(ex.request, pipeline.name) | {"config": cfg.model_dump(), "mode": cfg.mode_label}


@router.get("/history")
def history(p: PageParams = Depends(page_params), mine: bool = True, ctx: WorkspaceContext = Viewer):
    stmt = select(RetrievalRequest.id, RetrievalRequest.query, RetrievalRequest.created_at, RetrievalRequest.latency_ms,
                  RetrievalRequest.answer["abstained"].astext, RetrievalPipeline.name).outerjoin(
        RetrievalPipeline, RetrievalPipeline.id == RetrievalRequest.pipeline_id
    ).where(RetrievalRequest.workspace_id == ctx.workspace_id, RetrievalRequest.origin != "evaluation")
    if mine:
        stmt = stmt.where(RetrievalRequest.user_id == ctx.user.id)
    stmt = stmt.order_by(RetrievalRequest.created_at.desc())
    return paginate(ctx.db, stmt, p, lambda r: {"id": r[0], "query": r[1], "created_at": r[2], "latency_ms": r[3],
                                                "abstained": r[4] == "true", "pipeline_name": r[5]})


@router.get("/suggestions")
def suggestions(ctx: WorkspaceContext = Viewer):
    """Example queries come from the workspace's own evaluation datasets (real, labelled questions)."""
    rows = ctx.db.execute(
        select(EvaluationCase.question, EvaluationCase.category).join(EvaluationDataset)
        .where(EvaluationDataset.workspace_id == ctx.workspace_id, EvaluationCase.expected_behavior == "answer")
        .order_by(EvaluationCase.created_at).limit(40)
    ).all()
    seen, out = set(), []
    for q, cat in rows:
        if cat not in seen:
            seen.add(cat)
            out.append({"query": q, "category": cat})
    return out[:6]


def _get_request(ctx: WorkspaceContext, request_id: uuid.UUID) -> RetrievalRequest:
    r = ctx.db.get(RetrievalRequest, request_id)
    if not r or r.workspace_id != ctx.workspace_id:
        raise NotFound("Search request not found")
    # Requests can contain restricted passages: see app/services/visibility.py.
    if not request_visible(ctx.db, ctx.access, r):
        raise NotFound("Search request not found")
    return r


@router.get("/{request_id}")
def get_request(request_id: uuid.UUID, ctx: WorkspaceContext = Viewer):
    r = _get_request(ctx, request_id)
    name = ctx.db.get(RetrievalPipeline, r.pipeline_id).name if r.pipeline_id else None
    return request_out(r, name)


@router.get("/{request_id}/trace")
def get_trace(request_id: uuid.UUID, ctx: WorkspaceContext = Viewer):
    r = _get_request(ctx, request_id)
    spans = ctx.db.execute(select(TraceSpan).where(TraceSpan.trace_id == r.trace_id).order_by(TraceSpan.start_time)).scalars() if r.trace_id else []
    return {"trace_id": r.trace_id, "request_id": r.id, "stage_timings": r.stage_timings, "spans": [span_out(s) for s in spans]}


def span_out(s: TraceSpan) -> dict:
    return {"span_id": s.span_id, "parent_span_id": s.parent_span_id, "name": s.name, "status": s.status, "status_message": s.status_message,
            "start_time": s.start_time, "end_time": s.end_time, "duration_ms": s.duration_ms, "attributes": s.attributes, "events": s.events}


class FeedbackIn(BaseModel):
    rating: str = Field(pattern="^(up|down)$")
    note: str | None = Field(None, max_length=2000)


@router.post("/{request_id}/feedback")
def feedback(request_id: uuid.UUID, body: FeedbackIn, ctx: WorkspaceContext = Viewer):
    r = _get_request(ctx, request_id)
    r.feedback, r.feedback_note = body.rating, body.note
    ctx.db.commit()
    return {"id": r.id, "feedback": r.feedback}

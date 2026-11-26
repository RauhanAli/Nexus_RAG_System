"""End-to-end search: retrieval (stages 1-6) + generation (7) under one OpenTelemetry trace."""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.access import AccessContext
from app.generation.generator import GenerationResult, generate
from app.models import RetrievalPipeline, RetrievalRequest
from app.observability.tracing import StageTimer, current_trace_id, root_span
from app.providers.catalog import is_configured
from app.providers.llm import get_llm
from app.retrieval.config import PipelineConfig
from app.retrieval.engine import RetrievalEngine, RetrievalOutcome
from app.retrieval.filters import SearchFilters


@dataclass
class SearchExecution:
    request: RetrievalRequest
    outcome: RetrievalOutcome
    generation: GenerationResult | None


def _llm_rewriter(cfg: PipelineConfig):
    if cfg.generation_provider == "openai" and is_configured(cfg.generation_provider):
        llm = get_llm(cfg.generation_provider)

        def rewrite(q: str) -> str:
            r = llm.complete(
                system="Rewrite the user's question into a concise, keyword-rich search query for an enterprise knowledge base. "
                "Expand acronyms. Output only the query.",
                user=q, model=cfg.generation_model, temperature=0.0, max_tokens=100,
            )
            return r.text.strip()[:500] or q

        return rewrite
    return None


def run_search(
    db: Session,
    ctx: AccessContext,
    pipeline: RetrievalPipeline,
    version: int,
    cfg: PipelineConfig,
    query: str,
    filters: SearchFilters | None = None,
    *,
    generate_answer: bool = True,
    origin: str = "playground",
    persist: bool = True,
) -> SearchExecution:
    timer = StageTimer(ctx.workspace_id)
    started = time.perf_counter()
    with root_span("search.request", ctx.workspace_id, pipeline_id=str(pipeline.id), pipeline_version=version, origin=origin) as span:
        trace_id = current_trace_id()
        engine = RetrievalEngine(db, ctx, pipeline.index, cfg)
        outcome = engine.retrieve(query, filters, timer, _llm_rewriter(cfg) if cfg.query_rewrite == "llm" else None)
        gen = generate(outcome.query.normalized, outcome.context, cfg, timer, outcome.abstain_reason) if generate_answer else None
        latency = round((time.perf_counter() - started) * 1000, 2)
        span.set_attribute("latency_ms", latency)
        span.set_attribute("retrieved_chunk_ids", [c.chunk_id for c in outcome.context])

    answer = None
    if gen:
        answer = {
            **gen.answer.as_dict(),
            "provider": gen.provider, "model": gen.model, "note": gen.note, "skipped_reason": gen.skipped_reason,
        }
    req = RetrievalRequest(
        id=uuid.uuid4(), workspace_id=ctx.workspace_id, user_id=ctx.user_id if ctx.user_id.int else None,
        pipeline_id=pipeline.id, pipeline_version=version, origin=origin, query=query,
        normalized_query=outcome.query.normalized, rewritten_query=outcome.query.rewritten,
        filters=filters.model_dump(mode="json", exclude_none=True) if filters else {}, trace_id=trace_id,
        answer=answer, results=[c.public() for c in outcome.ranked[:50]],
        stage_timings={"timings_ms": timer.timings, "stages": outcome.stages, "abstain_reason": outcome.abstain_reason},
        latency_ms=latency, prompt_tokens=gen.prompt_tokens if gen else 0, completion_tokens=gen.completion_tokens if gen else 0,
        embedding_tokens=outcome.embedding_tokens, estimated_cost_usd=gen.cost_usd if gen else 0.0,
    )
    if persist:
        db.add(req)
        db.commit()
    return SearchExecution(req, outcome, gen)

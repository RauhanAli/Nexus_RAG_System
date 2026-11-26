"""Stage 7 — answer generation (provider-agnostic) + citation resolution."""
from __future__ import annotations

from dataclasses import dataclass

from app.generation.citations import ResolvedAnswer, resolve
from app.generation.extractive import compose
from app.generation.prompts import SYSTEM_PROMPT, build_user_prompt
from app.observability.tracing import StageTimer
from app.providers.catalog import estimate_cost
from app.providers.llm import get_llm
from app.retrieval.config import PipelineConfig
from app.retrieval.engine import Candidate


@dataclass
class GenerationResult:
    answer: ResolvedAnswer
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    skipped_reason: str | None = None
    note: str | None = None


def generate(question: str, passages: list[Candidate], cfg: PipelineConfig, timer: StageTimer, gate_reason: str | None) -> GenerationResult:
    if gate_reason or not passages:
        reason = gate_reason or "No authorized passages available"
        ans = ResolvedAnswer(text="", abstained=True, abstain_reason=reason, grounding={"status": "abstained"})
        return GenerationResult(ans, cfg.generation_provider, cfg.generation_model, 0, 0, 0.0, skipped_reason="evidence_gate")

    if cfg.generation_provider == "extractive":
        with timer.stage("generate.answer", provider="extractive", model=cfg.generation_model):
            raw = compose(question, passages, min_score=cfg.extractive_min_score)
        pt = ct = 0
        provider, model, note = "extractive", cfg.generation_model, "Extractive composer (no LLM)"
    else:
        llm = get_llm(cfg.generation_provider)
        with timer.stage("generate.answer", provider=cfg.generation_provider, model=cfg.generation_model, passages=len(passages)) as span:
            r = llm.complete(system=SYSTEM_PROMPT, user=build_user_prompt(question, passages), model=cfg.generation_model,
                             temperature=cfg.temperature, max_tokens=cfg.max_output_tokens)
            span.set_attribute("gen_ai.usage.input_tokens", r.prompt_tokens)
            span.set_attribute("gen_ai.usage.output_tokens", r.completion_tokens)
        raw, pt, ct, provider, model, note = r.text, r.prompt_tokens, r.completion_tokens, r.provider, r.model, r.note
        if r.refused:
            raw = "INSUFFICIENT_EVIDENCE: the model declined to answer this request."

    with timer.stage("citations.verify", passages=len(passages)) as span:
        answer = resolve(raw, passages)
        span.set_attribute("invalid_markers", len(answer.invalid_citations))
    return GenerationResult(answer, provider, model, pt, ct, estimate_cost(provider, model, pt, ct), note=note)

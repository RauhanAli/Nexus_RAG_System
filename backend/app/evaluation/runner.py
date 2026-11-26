"""Evaluation runs and experiments."""
from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access import AccessContext
from app.db import SessionLocal
from app.evaluation import metrics as M
from app.evaluation.judge import judge
from app.models import (
    ROLE_RANK,
    EvaluationCase,
    EvaluationResult,
    EvaluationRun,
    Experiment,
    RetrievalPipeline,
    WorkspaceMembership,
)
from app.observability.logging import get_logger
from app.providers.catalog import is_configured
from app.retrieval.config import PipelineConfig
from app.services.search import run_search

log = get_logger("nexus.eval")
HEADLINE = ["hit@1", "hit@5", "recall@5", "recall@10", "precision@5", "mrr@10", "ndcg@5", "ndcg@10", "evidence_hit@5"]


def _now() -> datetime:
    return datetime.now(UTC)


def effective_labels(case: EvaluationCase, role: str) -> tuple[dict[str, float], str]:
    """Labels as seen by ``role``: restricted relevance collapses to 'abstain' for lower roles."""
    if case.access_role and ROLE_RANK[role] < ROLE_RANK[case.access_role]:
        return {}, "abstain"
    return {r["document_id"]: float(r.get("grade", 1)) for r in case.relevant_documents}, case.expected_behavior


def _access_for(db: Session, run: EvaluationRun) -> AccessContext:
    m = db.execute(
        select(WorkspaceMembership).where(WorkspaceMembership.workspace_id == run.workspace_id, WorkspaceMembership.user_id == run.created_by)
    ).scalar_one_or_none()
    if m is None:
        raise PermissionError("Run creator is no longer a workspace member")
    real = AccessContext(m.user_id, run.workspace_id, m.role)
    return real if run.run_as_role == m.role else real.downgraded(run.run_as_role)


def evaluate_case(db: Session, run: EvaluationRun, case: EvaluationCase, ctx: AccessContext, pipeline: RetrievalPipeline, cfg: PipelineConfig) -> EvaluationResult:
    ex = run_search(db, ctx, pipeline, run.pipeline_version, cfg, case.question, generate_answer=run.generate_answers, origin="evaluation")
    grades, expected = effective_labels(case, run.run_as_role)
    ranked_docs = M.dedupe_documents([c.document_id for c in ex.outcome.ranked])
    chunk_texts = [c.text for c in ex.outcome.ranked]
    answer = ex.request.answer or {}
    abstained = answer.get("abstained") if run.generate_answers else ex.outcome.abstain_reason is not None

    m: dict = {"expected": expected, "category": case.category}
    failure = None
    if expected == "answer":
        m.update(M.retrieval_metrics(ranked_docs, grades, chunk_texts, case.evidence))
        m["false_abstention"] = 1.0 if abstained else 0.0
        if run.generate_answers and not abstained and case.reference_answer:
            m["answer_f1"] = round(M.token_f1(answer.get("text", ""), case.reference_answer), 4)
        cited_ok = True
        if run.generate_answers and not abstained:
            g = answer.get("grounding", {})
            m["citation_support"] = g.get("score")
            m["invalid_citations"] = g.get("invalid_markers_removed", 0)
            cited = {c["document_id"] for c in answer.get("citations", [])}
            if cited:
                # Label-based: what fraction of cited documents are labelled relevant for this question?
                m["citation_precision"] = len(cited & set(grades)) / len(cited)
                cited_ok = m["citation_precision"] >= 0.5 and any(grades.get(d, 0) >= 2 for d in cited)
        passed = m["hit@5"] == 1.0 and not abstained and cited_ok
        if m["hit@5"] < 1.0:
            r = m["first_relevant_rank"]
            failure = f"No relevant document in top 5 ({'first relevant at rank ' + str(r) if r else 'never retrieved'})"
        elif abstained:
            failure = "Abstained although relevant evidence was retrieved"
        elif not cited_ok:
            failure = "Answer cites documents that are not labelled relevant (e.g. a superseded or unrelated source)"
    else:
        m["correct_abstention"] = 1.0 if abstained else 0.0
        passed = bool(abstained)
        if not passed:
            failure = "Answered although no supporting evidence should be available" + (
                " to this role" if case.access_role else ""
            )

    judge_out = None
    if run.judge_model and run.generate_answers and not abstained and expected == "answer":
        provider, model = run.judge_model.split(":", 1)
        if is_configured(provider):
            try:
                judge_out = judge(provider, model, case.question, answer.get("text", ""), case.reference_answer,
                                  [c.text for c in ex.outcome.context])
            except Exception as e:  # noqa: BLE001
                judge_out = {"error": str(e)[:300]}

    req = ex.request
    return EvaluationResult(
        run_id=run.id, case_id=case.id, request_id=req.id, ranked_documents=ranked_docs[:20],
        ranked_chunks=[{"chunk_id": c.chunk_id, "document_id": c.document_id, "title": c.document_title,
                        "dense": c.dense_score, "bm25": c.bm25_score, "rerank": c.rerank_score, "rank": c.final_rank}
                       for c in ex.outcome.ranked[:10]],
        metrics=m, answer=answer.get("text") if answer else None, abstained=abstained, judge=judge_out,
        latency_ms=req.latency_ms, tokens=req.prompt_tokens + req.completion_tokens + (judge_out or {}).get("tokens", 0),
        cost_usd=req.estimated_cost_usd, passed=passed, failure_reason=failure,
    )


def aggregate(results: list[EvaluationResult]) -> dict:
    answerable = [r for r in results if r.metrics.get("expected") == "answer"]
    abstain = [r for r in results if r.metrics.get("expected") == "abstain"]
    out: dict = {"cases": len(results), "answerable_cases": len(answerable), "abstain_cases": len(abstain)}
    retrieval = {}
    keys = sorted({k for r in answerable for k, v in r.metrics.items() if isinstance(v, (int, float)) and k not in ("first_relevant_rank",)})
    for k in keys:
        retrieval[k] = M.mean([r.metrics.get(k) for r in answerable])
    out["retrieval"] = retrieval
    out["abstention"] = {
        "accuracy": M.mean([r.metrics.get("correct_abstention") for r in abstain]),
        "false_abstention_rate": M.mean([r.metrics.get("false_abstention") for r in answerable]),
    }
    judged = [r.judge for r in results if r.judge and "error" not in r.judge]
    out["model_judged"] = (
        {k: M.mean([j.get(k) for j in judged]) for k in ("faithfulness", "answer_relevance", "context_precision", "context_recall")}
        | {"judged_cases": len(judged), "judge": judged[0]["judge"]}
        if judged else None
    )
    lat = [r.latency_ms for r in results]
    out["operational"] = {
        "latency_avg_ms": M.mean(lat), "latency_p50_ms": M.percentile(lat, 0.5), "latency_p95_ms": M.percentile(lat, 0.95),
        "tokens_total": sum(r.tokens for r in results), "cost_usd_total": round(sum(r.cost_usd for r in results), 6),
    }
    out["pass_rate"] = M.mean([1.0 if r.passed else 0.0 for r in results])
    by_cat: dict[str, list[EvaluationResult]] = defaultdict(list)
    for r in results:
        by_cat[r.metrics.get("category", "other")].append(r)
    out["by_category"] = {
        cat: {"cases": len(rs), "pass_rate": M.mean([1.0 if r.passed else 0.0 for r in rs]),
              "hit@5": M.mean([r.metrics.get("hit@5") for r in rs]), "mrr@10": M.mean([r.metrics.get("mrr@10") for r in rs])}
        for cat, rs in sorted(by_cat.items())
    }
    return out


def execute_run(run_id: uuid.UUID) -> None:
    db = SessionLocal()
    try:
        run = db.get(EvaluationRun, run_id)
        if not run or run.status not in ("queued",):
            return
        run.status, run.started_at = "running", _now()
        db.commit()
        try:
            ctx = _access_for(db, run)
            pipeline = db.get(RetrievalPipeline, run.pipeline_id)
            cfg = PipelineConfig(**run.config_snapshot)
            cases = list(db.execute(select(EvaluationCase).where(EvaluationCase.dataset_id == run.dataset_id).order_by(EvaluationCase.created_at)).scalars())
            run.case_count = len(cases)
            db.commit()
            results = []
            for case in cases:
                res = evaluate_case(db, run, case, ctx, pipeline, cfg)
                db.add(res)
                results.append(res)
                run.completed_cases += 1
                db.commit()
            run.metrics = aggregate(results)
            run.status, run.finished_at = "completed", _now()
            db.commit()
        except Exception as e:  # noqa: BLE001
            db.rollback()
            run = db.get(EvaluationRun, run_id)
            run.status, run.error, run.finished_at = "failed", f"{type(e).__name__}: {e}"[:2000], _now()
            db.commit()
            log.warning("eval.failed", run_id=str(run_id), error=str(e))
    finally:
        db.close()


def execute_experiment(experiment_id: uuid.UUID) -> None:
    db = SessionLocal()
    try:
        exp = db.get(Experiment, experiment_id)
        if not exp:
            return
        run_ids = list(db.execute(select(EvaluationRun.id).where(EvaluationRun.experiment_id == exp.id, EvaluationRun.status == "queued")).scalars())
    finally:
        db.close()
    for rid in run_ids:
        execute_run(rid)
    db = SessionLocal()
    try:
        exp = db.get(Experiment, experiment_id)
        statuses = list(db.execute(select(EvaluationRun.status).where(EvaluationRun.experiment_id == exp.id)).scalars())
        exp.status = "completed" if statuses and all(s == "completed" for s in statuses) else "failed"
        exp.completed_at = _now()
        db.commit()
    finally:
        db.close()

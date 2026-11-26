"""Who may see *derived* artefacts (search requests, traces, ingestion logs, evaluation results).

Document ACLs protect retrieval itself; these rules make sure text that was retrieved under one
identity is not shown to someone with less access through a side channel (history, traces,
evaluation results). Admins and owners see everything in their workspace.
"""
from __future__ import annotations

from sqlalchemy import not_, select
from sqlalchemy.orm import Session

from app.core.access import AccessContext, can_read_document, document_access_clause
from app.models import ROLE_RANK, Document, EvaluationResult, EvaluationRun, IngestionJob, RetrievalRequest


def evaluation_role(db: Session, request_id) -> str | None:
    """Role an evaluation-originated request was executed as."""
    return db.execute(select(EvaluationRun.run_as_role).join(EvaluationResult, EvaluationResult.run_id == EvaluationRun.id)
                      .where(EvaluationResult.request_id == request_id)).scalar_one_or_none()


def request_visible(db: Session, ctx: AccessContext, r: RetrievalRequest) -> bool:
    if ctx.at_least("admin") or r.user_id == ctx.user_id:
        return True
    if r.origin == "evaluation":
        role = evaluation_role(db, r.id)
        return role is not None and ROLE_RANK[role] <= ctx.rank
    return False


def job_visible(db: Session, ctx: AccessContext, job: IngestionJob) -> bool:
    if ctx.at_least("admin") or job.document_id is None:
        return True
    doc = db.get(Document, job.document_id)
    return doc is not None and can_read_document(db, ctx, doc)


def hidden_ingestion_traces(ctx: AccessContext):
    """Subquery of ingestion trace ids for documents the caller cannot read."""
    return (select(IngestionJob.trace_id).join(Document, Document.id == IngestionJob.document_id)
            .where(IngestionJob.trace_id.is_not(None), Document.workspace_id == ctx.workspace_id, not_(document_access_clause(ctx))))


def readable_titles(db: Session, ctx: AccessContext) -> dict[str, str]:
    rows = db.execute(select(Document.id, Document.title).where(Document.workspace_id == ctx.workspace_id, document_access_clause(ctx))).all()
    return {str(i): t for i, t in rows}

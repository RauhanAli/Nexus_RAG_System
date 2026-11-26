import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.api.common import PageParams, page_params, paginate
from app.core.access import document_access_clause
from app.core.deps import Viewer, WorkspaceContext
from app.core.errors import NotFound
from app.models import Document, IngestionJob

router = APIRouter(prefix="/api/ingestion/jobs", tags=["ingestion"])


def job_out(row) -> dict:
    j, title = row
    return {"id": j.id, "document_id": j.document_id, "document_title": title, "source_id": j.source_id, "index_id": j.index_id,
            "kind": j.kind, "status": j.status, "stage": j.stage, "attempt": j.attempt, "error": j.error, "stage_log": j.stage_log,
            "trace_id": j.trace_id, "created_at": j.created_at, "started_at": j.started_at, "finished_at": j.finished_at}


@router.get("")
def list_jobs(status: str | None = None, index_id: uuid.UUID | None = None, p: PageParams = Depends(page_params), ctx: WorkspaceContext = Viewer):
    stmt = select(IngestionJob, Document.title).outerjoin(Document, Document.id == IngestionJob.document_id).where(
        IngestionJob.workspace_id == ctx.workspace_id,
        (IngestionJob.document_id.is_(None)) | document_access_clause(ctx.access),
    )
    if status:
        stmt = stmt.where(IngestionJob.status == status)
    if index_id:
        stmt = stmt.where(IngestionJob.index_id == index_id)
    return paginate(ctx.db, stmt.order_by(IngestionJob.created_at.desc()), p, job_out)


@router.get("/{job_id}")
def get_job(job_id: uuid.UUID, ctx: WorkspaceContext = Viewer):
    row = ctx.db.execute(select(IngestionJob, Document.title).outerjoin(Document, Document.id == IngestionJob.document_id).where(
        IngestionJob.id == job_id, IngestionJob.workspace_id == ctx.workspace_id,
        (IngestionJob.document_id.is_(None)) | document_access_clause(ctx.access))).first()
    if not row:
        raise NotFound("Job not found")
    return job_out(row)

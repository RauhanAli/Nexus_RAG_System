import uuid

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field, HttpUrl
from sqlalchemy import func, select

from app.api.common import client_ip
from app.core.access import document_access_clause
from app.core.audit import audit
from app.core.deps import Admin, Member, Viewer, WorkspaceContext
from app.core.errors import APIError, NotFound
from app.ingestion.extractors import ExtractionError, fetch_url
from app.ingestion.indexes import refresh_workspace_indexes
from app.ingestion.storage import storage
from app.models import Document, IngestionJob, KnowledgeSource
from app.services.documents import create_document, retry_document
from app.services.workspaces import CONNECTORS
from app.worker import dispatch_ingestion

router = APIRouter(prefix="/api/sources", tags=["sources"])

CONNECTOR_INFO = {
    "upload": {"label": "File upload", "status": "available", "formats": ["pdf", "docx", "txt", "md", "csv"]},
    "url": {"label": "Web page (URL)", "status": "available", "formats": ["html"]},
    "google_drive": {"label": "Google Drive", "status": "not_implemented", "requires": ["GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_SECRET"]},
    "notion": {"label": "Notion", "status": "not_implemented", "requires": ["NOTION_INTEGRATION_TOKEN"]},
    "slack": {"label": "Slack", "status": "not_implemented", "requires": ["SLACK_BOT_TOKEN"]},
    "confluence": {"label": "Confluence", "status": "not_implemented", "requires": ["CONFLUENCE_BASE_URL", "CONFLUENCE_API_TOKEN"]},
}


class SourceIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    source_type: str = Field(pattern="^(upload|url|google_drive|notion|slack|confluence)$")
    url: HttpUrl | None = None
    visibility: str = Field("workspace", pattern="^(workspace|restricted)$")


def source_out(ctx: WorkspaceContext, s: KnowledgeSource) -> dict:
    stats = ctx.db.execute(
        select(func.count(Document.id), func.count(Document.id).filter(Document.status == "failed"),
               func.count(Document.id).filter(Document.status.in_(["queued", "processing"])), func.coalesce(func.sum(Document.chunk_count), 0))
        .where(Document.source_id == s.id)
    ).one()
    total, failed, processing, chunks = stats
    status = s.status
    if status == "active" and processing:
        status = "syncing"
    elif status == "active" and failed:
        status = "error"
    last_err = s.last_error or ctx.db.execute(
        select(Document.error).where(Document.source_id == s.id, Document.status == "failed").order_by(Document.uploaded_at.desc()).limit(1)
    ).scalar()
    return {
        "id": s.id, "name": s.name, "source_type": s.source_type, "status": status, "config": s.config,
        "document_count": total, "failed_count": failed, "processing_count": processing, "chunk_count": int(chunks),
        "last_synced_at": s.last_synced_at, "created_at": s.created_at, "last_error": last_err,
        "connector": CONNECTOR_INFO.get(s.source_type),
    }


@router.get("/connectors")
def connectors(ctx: WorkspaceContext = Viewer):
    return [{"type": k, **v} for k, v in CONNECTOR_INFO.items()]


@router.get("")
def list_sources(ctx: WorkspaceContext = Viewer):
    rows = ctx.db.execute(select(KnowledgeSource).where(KnowledgeSource.workspace_id == ctx.workspace_id).order_by(KnowledgeSource.created_at)).scalars()
    return {"data": [source_out(ctx, s) for s in rows]}


def _get(ctx: WorkspaceContext, source_id: uuid.UUID) -> KnowledgeSource:
    s = ctx.db.get(KnowledgeSource, source_id)
    if not s or s.workspace_id != ctx.workspace_id:
        raise NotFound("Source not found")
    return s


def _ingest_url(ctx: WorkspaceContext, s: KnowledgeSource, url: str, visibility: str):
    try:
        data, final_url = fetch_url(url)
    except ExtractionError as e:
        raise APIError(str(e), code="url_fetch_failed", status_code=422) from e
    except Exception as e:  # network errors
        raise APIError(f"Could not fetch URL: {e}", code="url_fetch_failed", status_code=422) from e
    doc, job = create_document(ctx.db, workspace_id=ctx.workspace_id, source=s, filename=final_url[:500], data=data,
                               user_id=ctx.user.id, kind="url", source_uri=final_url, visibility=visibility)
    return doc, job


@router.post("", status_code=201)
def create_source(body: SourceIn, request: Request, ctx: WorkspaceContext = Member):
    if body.source_type in CONNECTORS:
        # Connector framework exists, but no OAuth app is configured: record it honestly as unconfigured.
        s = KnowledgeSource(workspace_id=ctx.workspace_id, name=body.name, source_type=body.source_type, status="unconfigured",
                            config={}, created_by=ctx.user.id,
                            last_error=f"{CONNECTOR_INFO[body.source_type]['label']} connector is not implemented in this build.")
        ctx.db.add(s)
        ctx.db.commit()
        return source_out(ctx, s)
    if body.source_type == "url" and not body.url:
        raise APIError("url is required for URL sources", code="validation_error", status_code=422)
    s = KnowledgeSource(workspace_id=ctx.workspace_id, name=body.name, source_type=body.source_type, status="active",
                        config={"url": str(body.url)} if body.url else {}, created_by=ctx.user.id)
    ctx.db.add(s)
    ctx.db.flush()
    job = None
    if body.source_type == "url":
        _, job = _ingest_url(ctx, s, str(body.url), body.visibility)
    audit(ctx.db, "source.created", workspace_id=ctx.workspace_id, user_id=ctx.user.id, target_type="source", target_id=s.id,
          details={"type": body.source_type}, ip=client_ip(request))
    ctx.db.commit()
    if job:
        dispatch_ingestion(job.id)
    return source_out(ctx, s)


@router.get("/{source_id}")
def get_source(source_id: uuid.UUID, ctx: WorkspaceContext = Viewer):
    return source_out(ctx, _get(ctx, source_id))


@router.get("/{source_id}/history")
def history(source_id: uuid.UUID, ctx: WorkspaceContext = Viewer):
    _get(ctx, source_id)
    rows = ctx.db.execute(
        select(IngestionJob, Document.title).outerjoin(Document, Document.id == IngestionJob.document_id)
        .where(IngestionJob.source_id == source_id, (IngestionJob.document_id.is_(None)) | document_access_clause(ctx.access))
        .order_by(IngestionJob.created_at.desc()).limit(200)
    ).all()
    return {"data": [{"id": j.id, "document_id": j.document_id, "document_title": t, "kind": j.kind, "status": j.status,
                      "stage": j.stage, "attempt": j.attempt, "error": j.error, "created_at": j.created_at,
                      "finished_at": j.finished_at, "trace_id": j.trace_id} for j, t in rows]}


@router.post("/{source_id}/sync")
def sync(source_id: uuid.UUID, request: Request, ctx: WorkspaceContext = Member):
    """URL sources: re-fetch; if content changed, replace the stored original and reprocess."""
    s = _get(ctx, source_id)
    if s.source_type != "url":
        raise APIError("Only URL sources can be synced; retry individual documents for uploads", code="not_syncable")
    url = s.config.get("url")
    doc = ctx.db.execute(select(Document).where(Document.source_id == s.id).order_by(Document.uploaded_at.desc())).scalars().first()
    try:
        data, final_url = fetch_url(url)
    except Exception as e:  # noqa: BLE001
        s.last_error = str(e)[:500]
        ctx.db.commit()
        raise APIError(f"Sync failed: {e}", code="url_fetch_failed", status_code=422) from e
    import hashlib

    digest = hashlib.sha256(data).hexdigest()
    s.last_error = None
    if doc and doc.content_hash == digest:
        from datetime import UTC, datetime

        s.last_synced_at = datetime.now(UTC)
        ctx.db.commit()
        return {"changed": False, "source": source_out(ctx, s)}
    if doc:
        doc.storage_path = storage().save(ctx.workspace_id, doc.id, "html", data)
        doc.content_hash, doc.size_bytes = digest, len(data)
        job = retry_document(ctx.db, doc, ctx.user.id, kind="reindex")
    else:
        _, job = _ingest_url(ctx, s, url, "workspace")
    audit(ctx.db, "source.synced", workspace_id=ctx.workspace_id, user_id=ctx.user.id, target_type="source", target_id=s.id, ip=client_ip(request))
    ctx.db.commit()
    dispatch_ingestion(job.id)
    return {"changed": True, "source": source_out(ctx, s)}


@router.post("/{source_id}/retry-failed")
def retry_failed(source_id: uuid.UUID, ctx: WorkspaceContext = Member):
    s = _get(ctx, source_id)
    docs = ctx.db.execute(select(Document).where(Document.source_id == s.id, Document.status == "failed")).scalars().all()
    jobs = [retry_document(ctx.db, d, ctx.user.id) for d in docs]
    ctx.db.commit()
    for j in jobs:
        dispatch_ingestion(j.id)
    return {"retried": len(jobs)}


@router.delete("/{source_id}", status_code=204)
def delete_source(source_id: uuid.UUID, request: Request, ctx: WorkspaceContext = Admin):
    s = _get(ctx, source_id)
    paths = ctx.db.execute(select(Document.storage_path).where(Document.source_id == s.id)).scalars().all()
    audit(ctx.db, "source.deleted", workspace_id=ctx.workspace_id, user_id=ctx.user.id, target_type="source", target_id=s.id,
          details={"name": s.name, "documents": len(paths)}, ip=client_ip(request))
    ctx.db.delete(s)  # documents, chunks, embeddings cascade in the database
    ctx.db.flush()
    refresh_workspace_indexes(ctx.db, ctx.workspace_id)
    ctx.db.commit()
    for p in paths:
        if p:
            storage().delete(p)

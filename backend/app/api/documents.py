import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select

from app.api.common import PageParams, client_ip, page_params, paginate
from app.config import get_settings
from app.core.access import can_read_document, document_access_clause
from app.core.audit import audit
from app.core.deps import Admin, Member, Viewer, WorkspaceContext
from app.core.errors import APIError, Conflict, NotFound
from app.ingestion.indexes import refresh_workspace_indexes
from app.ingestion.storage import storage
from app.models import (
    ChunkEmbedding,
    Document,
    DocumentChunk,
    DocumentPermission,
    IngestionJob,
    KnowledgeIndex,
    KnowledgeSource,
    User,
)
from app.services.documents import create_document, retry_document
from app.services.workspaces import upload_source
from app.worker import dispatch_ingestion

router = APIRouter(prefix="/api/documents", tags=["documents"])


def doc_out(d: Document) -> dict:
    return {
        "id": d.id, "title": d.title, "filename": d.filename, "source_id": d.source_id, "source_name": d.source.name if d.source else None,
        "source_type": d.source_type, "mime_type": d.mime_type, "source_uri": d.source_uri, "content_hash": d.content_hash,
        "size_bytes": d.size_bytes, "status": d.status, "error": d.error, "metadata": {k: v for k, v in d.doc_metadata.items() if k != "title_from"},
        "page_count": d.page_count, "char_count": d.char_count, "chunk_count": d.chunk_count, "indexing_config": d.indexing_config,
        "visibility": d.visibility, "uploaded_by": d.uploaded_by, "uploaded_at": d.uploaded_at, "indexed_at": d.indexed_at,
    }


def get_readable(ctx: WorkspaceContext, doc_id: uuid.UUID) -> Document:
    d = ctx.db.get(Document, doc_id)
    # Unauthorized and nonexistent are indistinguishable to the caller.
    if not d or not can_read_document(ctx.db, ctx.access, d):
        raise NotFound("Document not found")
    return d


@router.get("")
def list_documents(
    q: str | None = None,
    status: str | None = None,
    source_id: uuid.UUID | None = None,
    source_type: str | None = None,
    visibility: str | None = None,
    uploaded_after: datetime | None = None,
    uploaded_before: datetime | None = None,
    sort: str = Query("-uploaded_at", pattern="^-?(uploaded_at|title|chunk_count|size_bytes)$"),
    p: PageParams = Depends(page_params),
    ctx: WorkspaceContext = Viewer,
):
    stmt = select(Document).where(document_access_clause(ctx.access))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Document.title.ilike(like), Document.filename.ilike(like)))
    if status:
        stmt = stmt.where(Document.status == status)
    if source_id:
        stmt = stmt.where(Document.source_id == source_id)
    if source_type:
        stmt = stmt.where(Document.source_type == source_type)
    if visibility:
        stmt = stmt.where(Document.visibility == visibility)
    if uploaded_after:
        stmt = stmt.where(Document.uploaded_at >= uploaded_after)
    if uploaded_before:
        stmt = stmt.where(Document.uploaded_at <= uploaded_before)
    col = getattr(Document, sort.lstrip("-"))
    stmt = stmt.order_by(col.desc() if sort.startswith("-") else col.asc(), Document.id)
    return paginate(ctx.db, stmt, p, doc_out)


@router.post("/upload", status_code=201)
async def upload(
    request: Request,
    files: list[UploadFile] = File(...),
    source_id: uuid.UUID | None = Form(None),
    visibility: str = Form("workspace", pattern="^(workspace|restricted)$"),
    ctx: WorkspaceContext = Member,
):
    if len(files) > 20:
        raise APIError("At most 20 files per upload", code="too_many_files")
    if source_id:
        source = ctx.db.get(KnowledgeSource, source_id)
        if not source or source.workspace_id != ctx.workspace_id:
            raise NotFound("Source not found")
        if source.source_type != "upload":
            raise APIError("Files can only be uploaded to an upload source", code="invalid_source")
    else:
        source = upload_source(ctx.db, ctx.workspace_id)
    limit = get_settings().max_upload_mb * 1024 * 1024
    created, errors = [], []
    for f in files:
        data = await f.read(limit + 1)
        try:
            doc, job = create_document(ctx.db, workspace_id=ctx.workspace_id, source=source, filename=f.filename or "upload",
                                       data=data, user_id=ctx.user.id, visibility=visibility)
            if visibility == "restricted":
                ctx.db.add(DocumentPermission(document_id=doc.id, user_id=ctx.user.id, granted_by=ctx.user.id))
            ctx.db.commit()
            created.append((doc, job))
        except (APIError, Conflict) as e:
            ctx.db.rollback()
            errors.append({"filename": f.filename, "code": e.code, "message": e.message, "details": e.details})
    for doc, _job in created:
        audit(ctx.db, "document.uploaded", workspace_id=ctx.workspace_id, user_id=ctx.user.id, target_type="document",
              target_id=doc.id, details={"filename": doc.filename, "bytes": doc.size_bytes}, ip=client_ip(request))
    ctx.db.commit()
    for _, job in created:
        dispatch_ingestion(job.id)
    if not created and errors:
        e0 = errors[0]
        raise APIError(e0["message"], code=e0["code"], status_code=409 if e0["code"] == "duplicate_document" else 415, details=errors)
    return {"data": [doc_out(d) | {"job_id": j.id} for d, j in created], "errors": errors}


@router.get("/{doc_id}")
def get_document(doc_id: uuid.UUID, ctx: WorkspaceContext = Viewer):
    d = get_readable(ctx, doc_id)
    jobs = ctx.db.execute(select(IngestionJob).where(IngestionJob.document_id == d.id).order_by(IngestionJob.created_at.desc())).scalars()
    idx_rows = ctx.db.execute(
        select(KnowledgeIndex, func.count(DocumentChunk.id), func.count(ChunkEmbedding.chunk_id))
        .join(DocumentChunk, (DocumentChunk.index_id == KnowledgeIndex.id) & (DocumentChunk.document_id == d.id), isouter=True)
        .join(ChunkEmbedding, ChunkEmbedding.chunk_id == DocumentChunk.id, isouter=True)
        .where(KnowledgeIndex.workspace_id == ctx.workspace_id).group_by(KnowledgeIndex.id).order_by(KnowledgeIndex.created_at)
    ).all()
    uploader = ctx.db.get(User, d.uploaded_by) if d.uploaded_by else None
    return doc_out(d) | {
        "uploaded_by_name": uploader.name if uploader else None,
        "jobs": [{"id": j.id, "kind": j.kind, "status": j.status, "stage": j.stage, "attempt": j.attempt, "error": j.error,
                  "stage_log": j.stage_log, "trace_id": j.trace_id, "created_at": j.created_at, "started_at": j.started_at,
                  "finished_at": j.finished_at} for j in jobs],
        "index_status": [{"index_id": i.id, "index_name": i.name, "is_default": i.is_default, "index_status": i.status,
                          "embedding_model": i.embedding_model, "chunk_size": i.chunk_size, "chunk_overlap": i.chunk_overlap,
                          "chunks": c, "embeddings": e} for i, c, e in idx_rows],
        "can_manage": ctx.access.at_least("admin"),
    }


@router.get("/{doc_id}/content")
def get_content(doc_id: uuid.UUID, ctx: WorkspaceContext = Viewer):
    d = get_readable(ctx, doc_id)
    return {"id": d.id, "text": d.extracted_text or "", "char_count": d.char_count}


@router.get("/{doc_id}/chunks")
def get_chunks(doc_id: uuid.UUID, index_id: uuid.UUID | None = None, p: PageParams = Depends(page_params), ctx: WorkspaceContext = Viewer):
    d = get_readable(ctx, doc_id)
    if index_id is None:
        index_id = uuid.UUID(d.indexing_config["index_id"]) if d.indexing_config.get("index_id") else None
    stmt = (
        select(DocumentChunk, ChunkEmbedding.dim)
        .outerjoin(ChunkEmbedding, ChunkEmbedding.chunk_id == DocumentChunk.id)
        .where(DocumentChunk.document_id == d.id, DocumentChunk.index_id == index_id).order_by(DocumentChunk.ordinal)
    )
    return paginate(ctx.db, stmt, p, lambda r: {
        "id": r[0].id, "ordinal": r[0].ordinal, "text": r[0].text, "context_header": r[0].context_header,
        "token_count": r[0].token_count, "term_count": r[0].term_count, "page_start": r[0].page_start, "page_end": r[0].page_end,
        "section": r[0].section, "char_start": r[0].char_start, "char_end": r[0].char_end, "embedding_dim": r[1], "embedded": r[1] is not None,
    })


@router.post("/{doc_id}/retry")
def retry(doc_id: uuid.UUID, request: Request, ctx: WorkspaceContext = Member):
    d = get_readable(ctx, doc_id)
    if d.status != "failed":
        raise APIError("Only failed documents can be retried; use reindex for indexed documents", code="not_failed", status_code=409)
    job = retry_document(ctx.db, d, ctx.user.id)
    audit(ctx.db, "document.retry", workspace_id=ctx.workspace_id, user_id=ctx.user.id, target_type="document", target_id=d.id,
          details={"attempt": job.attempt}, ip=client_ip(request))
    ctx.db.commit()
    dispatch_ingestion(job.id)
    return {"job_id": job.id, "attempt": job.attempt}


@router.post("/{doc_id}/reindex")
def reindex(doc_id: uuid.UUID, request: Request, ctx: WorkspaceContext = Member):
    d = get_readable(ctx, doc_id)
    job = retry_document(ctx.db, d, ctx.user.id, kind="reindex")
    audit(ctx.db, "document.reindex", workspace_id=ctx.workspace_id, user_id=ctx.user.id, target_type="document", target_id=d.id, ip=client_ip(request))
    ctx.db.commit()
    dispatch_ingestion(job.id)
    return {"job_id": job.id, "attempt": job.attempt}


@router.delete("/{doc_id}", status_code=204)
def delete_document(doc_id: uuid.UUID, request: Request, ctx: WorkspaceContext = Admin):
    d = get_readable(ctx, doc_id)
    path = d.storage_path
    audit(ctx.db, "document.deleted", workspace_id=ctx.workspace_id, user_id=ctx.user.id, target_type="document", target_id=d.id,
          details={"title": d.title}, ip=client_ip(request))
    ctx.db.delete(d)
    ctx.db.flush()
    refresh_workspace_indexes(ctx.db, ctx.workspace_id)
    ctx.db.commit()
    if path:
        storage().delete(path)


class Grant(BaseModel):
    user_id: uuid.UUID | None = None
    min_role: str | None = Field(None, pattern="^(owner|admin|member|viewer)$")


class PermissionsIn(BaseModel):
    visibility: str = Field(pattern="^(workspace|restricted)$")
    grants: list[Grant] = []


def _perm_out(ctx: WorkspaceContext, d: Document) -> dict:
    rows = ctx.db.execute(select(DocumentPermission, User).outerjoin(User, User.id == DocumentPermission.user_id)
                          .where(DocumentPermission.document_id == d.id)).all()
    return {"visibility": d.visibility, "grants": [
        {"id": p.id, "user_id": p.user_id, "user_name": u.name if u else None, "user_email": u.email if u else None, "min_role": p.min_role}
        for p, u in rows]}


@router.get("/{doc_id}/permissions")
def get_permissions(doc_id: uuid.UUID, ctx: WorkspaceContext = Viewer):
    return _perm_out(ctx, get_readable(ctx, doc_id))


@router.put("/{doc_id}/permissions")
def set_permissions(doc_id: uuid.UUID, body: PermissionsIn, request: Request, ctx: WorkspaceContext = Admin):
    from app.models import WorkspaceMembership

    d = get_readable(ctx, doc_id)
    for g in body.grants:
        if (g.user_id is None) == (g.min_role is None):
            raise APIError("Each grant needs exactly one of user_id or min_role", code="validation_error", status_code=422)
        if g.user_id and not ctx.db.execute(select(WorkspaceMembership).where(WorkspaceMembership.workspace_id == ctx.workspace_id,
                                                                              WorkspaceMembership.user_id == g.user_id)).scalar_one_or_none():
            raise APIError("Grants can only target workspace members", code="validation_error", status_code=422)
    ctx.db.query(DocumentPermission).filter(DocumentPermission.document_id == d.id).delete()
    d.visibility = body.visibility
    for g in body.grants:
        ctx.db.add(DocumentPermission(document_id=d.id, user_id=g.user_id, min_role=g.min_role, granted_by=ctx.user.id))
    audit(ctx.db, "document.permissions_changed", workspace_id=ctx.workspace_id, user_id=ctx.user.id, target_type="document",
          target_id=d.id, details=body.model_dump(mode="json"), ip=client_ip(request))
    ctx.db.commit()
    return _perm_out(ctx, d)

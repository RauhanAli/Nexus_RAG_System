"""Document intake: validate → hash/dedupe → store original → create document + ingestion job."""
import hashlib
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.errors import APIError, Conflict
from app.ingestion.extractors import SUPPORTED, ExtractionError, detect_type, validate_content
from app.ingestion.storage import storage
from app.models import Document, IngestionJob, KnowledgeSource


def create_document(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    source: KnowledgeSource,
    filename: str,
    data: bytes,
    user_id: uuid.UUID | None,
    kind: str | None = None,
    title: str | None = None,
    source_uri: str | None = None,
    visibility: str = "workspace",
    metadata: dict | None = None,
) -> tuple[Document, IngestionJob]:
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    if len(data) > max_bytes:
        raise APIError(f"File exceeds the {get_settings().max_upload_mb} MB limit", code="file_too_large", status_code=413)
    try:
        kind = kind or detect_type(filename)
        if kind != "url":
            validate_content(kind, data)
    except ExtractionError as e:
        raise APIError(str(e), code="invalid_file", status_code=415) from e

    digest = hashlib.sha256(data).hexdigest()
    dup = db.execute(select(Document).where(Document.workspace_id == workspace_id, Document.content_hash == digest)).scalar_one_or_none()
    if dup:
        raise Conflict("An identical document already exists in this workspace", code="duplicate_document",
                       details={"document_id": str(dup.id), "title": dup.title})

    doc_id = uuid.uuid4()
    ext = "html" if kind == "url" else kind
    key = storage().save(workspace_id, doc_id, ext, data)
    meta = dict(metadata or {})
    if title:
        meta["title_from"] = "user"
    doc = Document(
        id=doc_id, workspace_id=workspace_id, source_id=source.id, title=(title or filename.rsplit(".", 1)[0])[:500],
        filename=filename[:500], source_type=kind, mime_type=SUPPORTED[kind], source_uri=source_uri, content_hash=digest,
        size_bytes=len(data), storage_path=key, status="queued", doc_metadata=meta, visibility=visibility, uploaded_by=user_id,
    )
    db.add(doc)
    db.flush()
    job = IngestionJob(workspace_id=workspace_id, document_id=doc.id, source_id=source.id, kind="ingest", created_by=user_id,
                       stage_log=[{"stage": "upload", "status": "succeeded", "at": doc.uploaded_at.isoformat() if doc.uploaded_at else None,
                                   "duration_ms": 0, "detail": {"bytes": len(data), "sha256": digest[:16], "type": kind}}])
    db.add(job)
    db.flush()
    return doc, job


def retry_document(db: Session, doc: Document, user_id: uuid.UUID | None, kind: str = "ingest") -> IngestionJob:
    last = db.execute(
        select(IngestionJob).where(IngestionJob.document_id == doc.id).order_by(IngestionJob.created_at.desc())
    ).scalars().first()
    if last and last.status in ("queued", "running"):
        raise Conflict("Document is already being processed", code="job_in_progress")
    doc.status, doc.error = "queued", None
    job = IngestionJob(workspace_id=doc.workspace_id, document_id=doc.id, source_id=doc.source_id, kind=kind,
                       attempt=(last.attempt + 1) if last else 1, created_by=user_id,
                       stage_log=[{"stage": "upload", "status": "succeeded", "at": None, "duration_ms": 0,
                                   "detail": {"reused_original": True, "retry_of": str(last.id) if last else None}}])
    db.add(job)
    db.flush()
    return job

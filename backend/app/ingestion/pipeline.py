"""Staged ingestion: upload → extract → normalize → chunk → embed → index → complete.

Each stage is timed, traced (OpenTelemetry) and appended to ``ingestion_jobs.stage_log``.
Indexing for a (document, index) pair is idempotent: existing chunks are deleted and new
ones inserted in the same transaction, so a retry can never produce duplicates.
"""
from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.ingestion.chunking import Chunk, chunk_blocks, normalize_blocks
from app.ingestion.extractors import Extracted, extract
from app.ingestion.indexes import refresh_index_stats
from app.ingestion.storage import storage
from app.models import ChunkEmbedding, Document, DocumentChunk, IngestionJob, KnowledgeIndex
from app.observability.logging import get_logger
from app.observability.tracing import StageTimer, current_trace_id, root_span
from app.providers.embeddings import get_embedder

log = get_logger("nexus.ingestion")
STAGES = ["upload", "extract", "normalize", "chunk", "embed", "index", "complete"]


def _now() -> datetime:
    return datetime.now(UTC)


class StageLog:
    def __init__(self, db: Session, job: IngestionJob):
        self.db, self.job = db, job

    def record(self, stage: str, status: str, started: float, **detail) -> None:
        entry = {
            "stage": stage,
            "status": status,
            "at": _now().isoformat(),
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            "detail": detail,
        }
        self.job.stage_log = [*self.job.stage_log, entry]
        self.job.stage = stage
        self.db.commit()


def target_indexes(db: Session, workspace_id: uuid.UUID, only: uuid.UUID | None) -> list[KnowledgeIndex]:
    q = select(KnowledgeIndex).where(KnowledgeIndex.workspace_id == workspace_id)
    if only:
        q = q.where(KnowledgeIndex.id == only)
    else:
        q = q.where((KnowledgeIndex.status.in_(["ready", "building"])) | (KnowledgeIndex.is_default.is_(True)))
    return list(db.execute(q.order_by(KnowledgeIndex.created_at)).scalars())


def load_extracted(doc: Document) -> Extracted:
    data = storage().read(doc.storage_path) if doc.storage_path else b""
    return extract(doc.source_type, data, url=doc.source_uri)


def index_document(db: Session, doc: Document, index: KnowledgeIndex, extracted: Extracted, timer: StageTimer, log_: StageLog | None):
    """Chunk + embed + store one document for one index. Returns (chunks, embedding_tokens)."""
    t = time.perf_counter()
    with timer.stage("ingest.chunk", index_id=str(index.id), chunk_size=index.chunk_size, chunk_overlap=index.chunk_overlap) as span:
        blocks = normalize_blocks(extracted.blocks)
        full_text, chunks = chunk_blocks(blocks, index.chunk_size, index.chunk_overlap)
        span.set_attribute("chunk_count", len(chunks))
    if log_:
        log_.record("chunk", "succeeded", t, index=index.name, chunks=len(chunks),
                    avg_tokens=round(sum(c.token_count for c in chunks) / max(1, len(chunks)), 1))

    title = doc.title
    headers = [_header(title, c.section) for c in chunks]
    t = time.perf_counter()
    with timer.stage("ingest.embed", provider=index.embedding_provider, model=index.embedding_model, inputs=len(chunks)) as span:
        embedder = get_embedder(index.embedding_provider, index.embedding_model)
        result = embedder.embed_documents([f"{h}\n{c.text}" for h, c in zip(headers, chunks)])
        span.set_attribute("embedding_tokens", result.tokens)
    if log_:
        log_.record("embed", "succeeded", t, provider=index.embedding_provider, model=index.embedding_model,
                    vectors=len(result.vectors), dim=index.embedding_dim, tokens=result.tokens)

    t = time.perf_counter()
    with timer.stage("ingest.index", index_id=str(index.id)):
        _store(db, doc, index, chunks, headers, result.vectors)
    if log_:
        log_.record("index", "succeeded", t, index=index.name, chunks=len(chunks))
    return full_text, chunks, result.tokens


def _header(title: str, section: str | None) -> str:
    """Title › section path, without repeating the title when the section path already starts with it."""
    if not section:
        return title
    if section == title or section.startswith(title + " › "):
        return section
    return f"{title} › {section}"


def _store(db: Session, doc: Document, index: KnowledgeIndex, chunks: list[Chunk], headers: list[str], vectors: list[list[float]]) -> None:
    # Idempotent replace within one transaction (embeddings cascade with chunks).
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == doc.id, DocumentChunk.index_id == index.id))
    rows = []
    for c, h, v in zip(chunks, headers, vectors, strict=True):
        cid = uuid.uuid4()
        db.add(
            DocumentChunk(
                id=cid, workspace_id=doc.workspace_id, document_id=doc.id, index_id=index.id, ordinal=c.ordinal,
                text=c.text, context_header=h, token_count=c.token_count, page_start=c.page_start, page_end=c.page_end,
                section=c.section, char_start=c.char_start, char_end=c.char_end,
            )
        )
        rows.append(ChunkEmbedding(chunk_id=cid, index_id=index.id, dim=index.embedding_dim, embedding=v))
    db.flush()
    db.add_all(rows)
    db.flush()
    # BM25 needs the number of (non-stopword) term occurrences per chunk.
    db.execute(
        text(
            "UPDATE document_chunks SET term_count = "
            "(SELECT coalesce(sum(array_length(positions, 1)), 0) FROM unnest(tsv)) "
            "WHERE document_id = :d AND index_id = :i"
        ),
        {"d": doc.id, "i": index.id},
    )


def run_ingestion_job(job_id: uuid.UUID) -> None:
    db = SessionLocal()
    try:
        job = db.get(IngestionJob, job_id)
        if not job or job.status in ("succeeded", "running"):
            return
        if job.kind == "build_index":
            return _run_build_index(db, job)
        _run_document_job(db, job)
    finally:
        db.close()


def _run_document_job(db: Session, job: IngestionJob) -> None:
    doc = db.get(Document, job.document_id)
    if doc is None:
        job.status, job.error, job.finished_at = "failed", "Document was deleted", _now()
        db.commit()
        return
    job.status, job.started_at = "running", _now()
    doc.status, doc.error = "processing", None
    db.commit()
    timer = StageTimer(doc.workspace_id)
    slog = StageLog(db, job)
    stage = "extract"
    try:
        with root_span("ingest.document", doc.workspace_id, document_id=str(doc.id), job_id=str(job.id), attempt=job.attempt):
            job.trace_id = current_trace_id()
            t = time.perf_counter()
            with timer.stage("ingest.extract", source_type=doc.source_type, size_bytes=doc.size_bytes):
                extracted = load_extracted(doc)
            slog.record("extract", "succeeded", t, blocks=len(extracted.blocks), pages=extracted.page_count,
                        extractor=doc.source_type)

            stage = "normalize"
            t = time.perf_counter()
            with timer.stage("ingest.normalize"):
                blocks = normalize_blocks(extracted.blocks)
            if not blocks:
                raise ValueError("Document contains no text after normalization")
            slog.record("normalize", "succeeded", t, blocks=len(blocks), chars=sum(len(b.text) for b in blocks))

            stage = "chunk"
            indexes = target_indexes(db, doc.workspace_id, job.index_id)
            if not indexes:
                raise ValueError("Workspace has no knowledge index configured")
            default_chunks = None
            full_text = ""
            for idx in indexes:
                stage = "chunk"
                full_text, chunks, _ = index_document(db, doc, idx, extracted, timer, slog)
                if idx.is_default or default_chunks is None:
                    default_chunks = (idx, chunks)
            stage = "complete"
            idx0, chunks0 = default_chunks
            doc.extracted_text = full_text
            doc.char_count = len(full_text)
            doc.page_count = extracted.page_count
            doc.chunk_count = len(chunks0)
            if extracted.title and doc.doc_metadata.get("title_from") != "user":
                doc.title = extracted.title[:500]
            doc.doc_metadata = {**doc.doc_metadata, **{k: v for k, v in extracted.metadata.items() if k not in doc.doc_metadata}}
            doc.indexing_config = {
                "index_id": str(idx0.id), "chunk_size": idx0.chunk_size, "chunk_overlap": idx0.chunk_overlap,
                "chunking_strategy": idx0.chunking_strategy, "embedding_provider": idx0.embedding_provider,
                "embedding_model": idx0.embedding_model, "embedding_dim": idx0.embedding_dim,
                "indexes": [str(i.id) for i in indexes],
            }
            doc.status, doc.indexed_at = "indexed", _now()
            for idx in indexes:
                refresh_index_stats(db, idx)
                if idx.status == "pending" and idx.is_default:
                    idx.status, idx.built_at = "ready", _now()
            if doc.source:
                doc.source.last_synced_at = _now()
            job.status, job.finished_at = "succeeded", _now()
            slog.record("complete", "succeeded", time.perf_counter(), chunks=len(chunks0))
            log.info("ingestion.succeeded", document_id=str(doc.id), chunks=len(chunks0))
    except Exception as e:  # noqa: BLE001 — any failure is recorded on the job
        db.rollback()
        job = db.get(IngestionJob, job.id)
        doc = db.get(Document, job.document_id)
        msg = f"{type(e).__name__}: {e}"[:2000]
        job.status, job.error, job.finished_at, job.stage = "failed", msg, _now(), stage
        job.stage_log = [*job.stage_log, {"stage": stage, "status": "failed", "at": _now().isoformat(), "duration_ms": 0, "detail": {"error": msg}}]
        if doc:
            doc.status, doc.error = "failed", msg
        db.commit()
        log.warning("ingestion.failed", job_id=str(job.id), stage=stage, error=msg)


def _run_build_index(db: Session, job: IngestionJob) -> None:
    """Explicit (re)index of every document into a new index configuration."""
    index = db.get(KnowledgeIndex, job.index_id)
    job.status, job.started_at = "running", _now()
    index.status, index.error = "building", None
    db.commit()
    timer = StageTimer(job.workspace_id)
    slog = StageLog(db, job)
    docs = list(db.execute(select(Document).where(Document.workspace_id == job.workspace_id, Document.status == "indexed")).scalars())
    failures = []
    with root_span("ingest.build_index", job.workspace_id, index_id=str(index.id), documents=len(docs)):
        job.trace_id = current_trace_id()
        slog.record("start", "succeeded", time.perf_counter(), documents_total=len(docs), index=index.name)
        for doc in docs:
            t = time.perf_counter()
            try:
                extracted = load_extracted(doc)
                _, chunks, _ = index_document(db, doc, index, extracted, timer, None)
                db.commit()
                slog.record("index", "succeeded", t, document_id=str(doc.id), chunks=len(chunks))
            except Exception as e:  # noqa: BLE001
                db.rollback()
                failures.append({"document_id": str(doc.id), "error": str(e)[:300]})
                slog.record("index", "failed", t, document_id=str(doc.id), error=str(e)[:300])
        refresh_index_stats(db, index)
        index.status = "failed" if failures and len(failures) == len(docs) else "ready"
        index.error = f"{len(failures)} document(s) failed" if failures else None
        index.built_at = _now()
        job.status = "failed" if index.status == "failed" else "succeeded"
        job.error = index.error
        job.finished_at = _now()
        slog.record("complete", job.status, time.perf_counter(), documents=len(docs), failures=len(failures))

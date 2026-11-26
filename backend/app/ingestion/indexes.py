"""Knowledge index (chunking + embedding configuration) management."""
import hashlib
import uuid

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import KnowledgeIndex
from app.providers.embeddings import model_dim


def default_index_spec() -> dict:
    from app.config import get_settings

    s = get_settings()
    return dict(chunk_size=400, chunk_overlap=60, embedding_provider=s.default_embedding_provider, embedding_model=s.default_embedding_model)


def fingerprint(strategy: str, chunk_size: int, chunk_overlap: int, provider: str, model: str) -> str:
    raw = f"{strategy}|{chunk_size}|{chunk_overlap}|{provider}|{model}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def ensure_vector_index(db: Session, dim: int) -> None:
    """Create a partial HNSW expression index for this dimension if one doesn't exist.

    pgvector HNSW supports up to 2,000 dims for ``vector``; larger spaces fall back to exact scan.
    """
    if dim > 2000:
        return
    db.execute(
        text(
            f"CREATE INDEX IF NOT EXISTS ix_chunk_emb_hnsw_{int(dim)} ON chunk_embeddings "
            f"USING hnsw ((embedding::vector({int(dim)})) vector_cosine_ops) WHERE dim = {int(dim)}"
        )
    )


def find_or_create_index(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    chunk_size: int,
    chunk_overlap: int,
    embedding_provider: str,
    embedding_model: str,
    strategy: str = "structure_recursive",
    created_by: uuid.UUID | None = None,
    is_default: bool = False,
) -> tuple[KnowledgeIndex, bool]:
    fp = fingerprint(strategy, chunk_size, chunk_overlap, embedding_provider, embedding_model)
    existing = db.execute(
        select(KnowledgeIndex).where(KnowledgeIndex.workspace_id == workspace_id, KnowledgeIndex.fingerprint == fp)
    ).scalar_one_or_none()
    if existing:
        return existing, False
    dim = model_dim(embedding_provider, embedding_model)
    idx = KnowledgeIndex(
        workspace_id=workspace_id,
        name=f"{embedding_model.split('/')[-1]} · {chunk_size}/{chunk_overlap}",
        fingerprint=fp,
        chunking_strategy=strategy,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        embedding_provider=embedding_provider,
        embedding_model=embedding_model,
        embedding_dim=dim,
        status="pending",
        is_default=is_default,
        created_by=created_by,
    )
    db.add(idx)
    db.flush()
    ensure_vector_index(db, dim)
    return idx, True


def refresh_index_stats(db: Session, index: KnowledgeIndex) -> None:
    row = db.execute(
        text("SELECT count(*), coalesce(avg(term_count), 0) FROM document_chunks WHERE index_id = :i"), {"i": index.id}
    ).one()
    index.chunk_count, index.avg_chunk_terms = int(row[0]), float(row[1])


def refresh_workspace_indexes(db: Session, workspace_id: uuid.UUID) -> None:
    """Recompute N / avgdl after deletions so BM25 statistics stay correct."""
    for idx in db.execute(select(KnowledgeIndex).where(KnowledgeIndex.workspace_id == workspace_id)).scalars():
        refresh_index_stats(db, idx)

"""Stage 2 — dense retrieval with pgvector (cosine distance, HNSW + iterative scan)."""
import uuid
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.access import ACL_SQL, AccessContext, acl_params
from app.retrieval.filters import SearchFilters, filter_sql


@dataclass
class DenseHit:
    chunk_id: uuid.UUID
    score: float  # cosine similarity
    rank: int


def dense_search(
    db: Session,
    ctx: AccessContext,
    index_id: uuid.UUID,
    dim: int,
    query_vector: list[float],
    top_k: int,
    filters: SearchFilters | None = None,
    threshold: float = 0.0,
) -> list[DenseHit]:
    dim = int(dim)  # inlined into SQL so the planner can match the per-dimension partial index
    fsql, fparams = filter_sql(filters)
    # Filtered HNSW: keep scanning until enough rows survive the ACL/filter predicates.
    db.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))
    db.execute(text("SET LOCAL hnsw.ef_search = 200"))
    sql = f"""
        SELECT c.id, 1 - (e.embedding::vector({dim}) <=> CAST(:q AS vector({dim}))) AS score
        FROM chunk_embeddings e
        JOIN document_chunks c ON c.id = e.chunk_id
        JOIN documents d ON d.id = c.document_id
        WHERE e.dim = {dim} AND e.index_id = :index_id AND c.workspace_id = :acl_ws
          AND d.status = 'indexed' AND {ACL_SQL} {fsql}
        ORDER BY e.embedding::vector({dim}) <=> CAST(:q AS vector({dim}))
        LIMIT :k
    """
    rows = db.execute(
        text(sql),
        {"q": "[" + ",".join(f"{x:.7f}" for x in query_vector) + "]", "index_id": index_id, "k": top_k, **acl_params(ctx), **fparams},
    ).all()
    # relaxed_order can return slightly out-of-order rows; restore exact order.
    rows = sorted(((r[0], float(r[1])) for r in rows), key=lambda r: -r[1])
    return [DenseHit(cid, s, i + 1) for i, (cid, s) in enumerate(r for r in rows if r[1] >= threshold)]

"""Stage 3 — sparse retrieval: Okapi BM25 on top of PostgreSQL full-text search.

PostgreSQL does tokenisation, stemming, stop-word removal and candidate generation via a
GIN index (``tsv @@ query``). Scoring is true BM25 rather than ``ts_rank``:

    score(D, Q) = Σ_t  idf(t) · tf(t,D)·(k1+1) / (tf(t,D) + k1·(1 − b + b·|D|/avgdl))
    idf(t)      = ln(1 + (N − df(t) + 0.5) / (df(t) + 0.5))

* tf comes from the tsvector position lists, |D| from ``document_chunks.term_count``.
* N and avgdl are index-level statistics maintained at ingestion time; df is computed at
  query time over the whole index (corpus-level IDF, as Elasticsearch/OpenSearch do).

``SparseRetriever`` is the seam for swapping in Elasticsearch/OpenSearch later.
"""
from __future__ import annotations

import math
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Protocol

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.access import ACL_SQL, AccessContext, acl_params
from app.models import KnowledgeIndex
from app.retrieval.filters import SearchFilters, filter_sql


@dataclass
class SparseHit:
    chunk_id: uuid.UUID
    score: float
    rank: int
    matched_terms: list[str] = field(default_factory=list)


class SparseRetriever(Protocol):
    def search(self, query: str, top_k: int, filters: SearchFilters | None) -> list[SparseHit]: ...


def _quote_lexeme(lex: str) -> str:
    return "'" + lex.replace("\\", "\\\\").replace("'", "''") + "'"


class PostgresBM25:
    candidate_limit = 2000

    def __init__(self, db: Session, ctx: AccessContext, index: KnowledgeIndex, k1: float = 1.2, b: float = 0.75):
        self.db, self.ctx, self.index, self.k1, self.b = db, ctx, index, k1, b

    def query_terms(self, query: str) -> dict[str, int]:
        rows = self.db.execute(
            text("SELECT lexeme, coalesce(array_length(positions, 1), 1) FROM unnest(to_tsvector('english', :q))"), {"q": query}
        ).all()
        return {r[0]: int(r[1]) for r in rows}

    def search(self, query: str, top_k: int, filters: SearchFilters | None = None) -> list[SparseHit]:
        qterms = self.query_terms(query)
        if not qterms:
            return []
        lexemes = list(qterms)
        tsq = " | ".join(_quote_lexeme(t) for t in lexemes)
        # Document frequency per term across the index (GIN-backed counts).
        df = {
            r[0]: int(r[1])
            for r in self.db.execute(
                text(
                    "SELECT l, (SELECT count(*) FROM document_chunks c WHERE c.index_id = :i AND c.tsv @@ CAST(quote_literal(l) AS tsquery)) "
                    "FROM unnest(CAST(:lex AS text[])) AS l"
                ),
                {"i": self.index.id, "lex": lexemes},
            ).all()
        }
        n_docs = max(1, self.index.chunk_count)
        avgdl = self.index.avg_chunk_terms or 1.0
        fsql, fparams = filter_sql(filters)
        rows = self.db.execute(
            text(
                f"""
                WITH cand AS (
                    SELECT c.id, c.term_count, c.tsv, md5(c.text) AS h
                    FROM document_chunks c JOIN documents d ON d.id = c.document_id
                    WHERE c.index_id = :i AND c.workspace_id = :acl_ws AND d.status = 'indexed'
                      AND c.tsv @@ CAST(:tsq AS tsquery) AND {ACL_SQL} {fsql}
                    ORDER BY ts_rank(c.tsv, CAST(:tsq AS tsquery)) DESC, md5(c.text)
                    LIMIT :lim
                )
                SELECT cand.id, cand.term_count, u.lexeme, coalesce(array_length(u.positions, 1), 1), cand.h
                FROM cand, unnest(cand.tsv) AS u
                WHERE u.lexeme = ANY(CAST(:lex AS text[]))
                """
            ),
            {"i": self.index.id, "tsq": tsq, "lex": lexemes, "lim": self.candidate_limit, **acl_params(self.ctx), **fparams},
        ).all()
        tf: dict[uuid.UUID, dict[str, int]] = defaultdict(dict)
        dl: dict[uuid.UUID, int] = {}
        stable: dict[uuid.UUID, str] = {}  # content hash: tie-break that survives re-ingestion
        for cid, term_count, lex, count, h in rows:
            stable[cid] = h
            tf[cid][lex] = int(count)
            dl[cid] = int(term_count) or 1
        scored = []
        for cid, terms in tf.items():
            s = 0.0
            for t, f in terms.items():
                idf = math.log(1 + (n_docs - df.get(t, 0) + 0.5) / (df.get(t, 0) + 0.5))
                s += qterms[t] * idf * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl[cid] / avgdl))
            scored.append((cid, s, sorted(terms)))
        scored.sort(key=lambda x: (-round(x[1], 9), stable[x[0]]))
        return [SparseHit(cid, round(s, 6), i + 1, terms) for i, (cid, s, terms) in enumerate(scored[:top_k])]

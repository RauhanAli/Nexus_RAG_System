import uuid
from datetime import datetime

from pydantic import BaseModel


class SearchFilters(BaseModel):
    source_ids: list[uuid.UUID] | None = None
    document_ids: list[uuid.UUID] | None = None
    source_types: list[str] | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None


def filter_sql(f: SearchFilters | None) -> tuple[str, dict]:
    if f is None:
        return "", {}
    clauses, params = [], {}
    if f.source_ids:
        clauses.append("d.source_id = ANY(:f_sources)")
        params["f_sources"] = f.source_ids
    if f.document_ids:
        clauses.append("d.id = ANY(:f_docs)")
        params["f_docs"] = f.document_ids
    if f.source_types:
        clauses.append("d.source_type = ANY(:f_types)")
        params["f_types"] = f.source_types
    if f.date_from:
        clauses.append("d.uploaded_at >= :f_from")
        params["f_from"] = f.date_from
    if f.date_to:
        clauses.append("d.uploaded_at <= :f_to")
        params["f_to"] = f.date_to
    return ("".join(f" AND {c}" for c in clauses), params)

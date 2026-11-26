from typing import Any

from fastapi import Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session


class PageParams(BaseModel):
    page: int
    page_size: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def page_params(page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200)) -> PageParams:
    return PageParams(page=page, page_size=page_size)


def paginate(db: Session, stmt, p: PageParams, serialize) -> dict[str, Any]:
    total = db.execute(select(func.count()).select_from(stmt.order_by(None).subquery())).scalar_one()
    rows = db.execute(stmt.offset(p.offset).limit(p.page_size)).unique().all()
    items = [serialize(r[0] if len(r) == 1 else r) for r in rows]
    return {"data": items, "meta": {"page": p.page, "page_size": p.page_size, "total": total}}


def client_ip(request) -> str | None:
    return request.client.host if request and request.client else None

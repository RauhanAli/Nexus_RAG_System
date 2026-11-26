"""Document-level access control — the single source of truth.

Rules
-----
* Every query is scoped to exactly one workspace.
* ``visibility = 'workspace'`` documents are readable by every member of the workspace.
* ``visibility = 'restricted'`` documents are readable by owners/admins, by users with an
  explicit grant, and by members whose role rank >= a role grant's ``min_role``.

The same rule is expressed twice: as a SQL predicate (used inside retrieval queries so
unauthorized chunks are never even scored) and as a Python check (used as defence in depth
before context construction). ``tests/test_permissions.py`` asserts both agree.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import exists, or_, select, text
from sqlalchemy.orm import Session

from app.models import ROLE_RANK, Document, DocumentPermission


@dataclass(frozen=True)
class AccessContext:
    user_id: uuid.UUID
    workspace_id: uuid.UUID
    role: str

    @property
    def rank(self) -> int:
        return ROLE_RANK[self.role]

    @property
    def sees_all_documents(self) -> bool:
        return self.rank >= ROLE_RANK["admin"]

    def at_least(self, role: str) -> bool:
        return self.rank >= ROLE_RANK[role]

    def downgraded(self, role: str) -> AccessContext:
        """Return a context with *fewer* privileges (used by evaluation 'run as role')."""
        if ROLE_RANK[role] > self.rank:
            raise ValueError("Cannot escalate privileges")
        # A simulated lower role must not inherit the real user's personal grants.
        return AccessContext(user_id=uuid.UUID(int=0), workspace_id=self.workspace_id, role=role)


def document_access_clause(ctx: AccessContext):
    """SQLAlchemy boolean expression restricting ``Document`` rows to what ``ctx`` may read."""
    scope = Document.workspace_id == ctx.workspace_id
    if ctx.sees_all_documents:
        return scope
    grant = exists().where(
        DocumentPermission.document_id == Document.id,
        or_(
            DocumentPermission.user_id == ctx.user_id,
            DocumentPermission.min_role.in_([r for r, rank in ROLE_RANK.items() if rank <= ctx.rank]),
        ),
    )
    return scope & or_(Document.visibility == "workspace", grant)


ACL_SQL = """
d.workspace_id = :acl_ws AND (
    :acl_all OR d.visibility = 'workspace' OR EXISTS (
        SELECT 1 FROM document_permissions p
        WHERE p.document_id = d.id
          AND (p.user_id = :acl_uid OR p.min_role = ANY(:acl_roles))
    )
)
"""


def acl_params(ctx: AccessContext) -> dict:
    return {
        "acl_ws": ctx.workspace_id,
        "acl_all": ctx.sees_all_documents,
        "acl_uid": ctx.user_id,
        "acl_roles": [r for r, rank in ROLE_RANK.items() if rank <= ctx.rank],
    }


def can_read_document(db: Session, ctx: AccessContext, document: Document) -> bool:
    if document.workspace_id != ctx.workspace_id:
        return False
    if ctx.sees_all_documents or document.visibility == "workspace":
        return True
    roles = [r for r, rank in ROLE_RANK.items() if rank <= ctx.rank]
    q = select(DocumentPermission.id).where(
        DocumentPermission.document_id == document.id,
        or_(DocumentPermission.user_id == ctx.user_id, DocumentPermission.min_role.in_(roles)),
    )
    return db.execute(q.limit(1)).first() is not None


def readable_document_ids(db: Session, ctx: AccessContext, ids: list[uuid.UUID]) -> set[uuid.UUID]:
    if not ids:
        return set()
    rows = db.execute(
        text(f"SELECT d.id FROM documents d WHERE d.id = ANY(:ids) AND {ACL_SQL}"),
        {"ids": ids, **acl_params(ctx)},
    )
    return {r[0] for r in rows}

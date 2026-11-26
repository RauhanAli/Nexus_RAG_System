"""FastAPI dependencies: authentication and workspace/role resolution."""
import uuid
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access import AccessContext
from app.core.errors import Forbidden, NotFound, Unauthorized
from app.core.security import COOKIE_NAME, decode_token
from app.db import get_db
from app.models import ROLE_RANK, User, Workspace, WorkspaceMembership


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(COOKIE_NAME)
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        token = auth[7:].strip()
    if not token:
        raise Unauthorized("Authentication required")
    user_id = decode_token(token)
    user = db.get(User, user_id) if user_id else None
    if not user:
        raise Unauthorized("Invalid or expired session")
    return user


@dataclass
class WorkspaceContext:
    user: User
    workspace: Workspace
    role: str
    db: Session

    @property
    def access(self) -> AccessContext:
        return AccessContext(user_id=self.user.id, workspace_id=self.workspace.id, role=self.role)

    @property
    def workspace_id(self) -> uuid.UUID:
        return self.workspace.id


def workspace_context(
    x_workspace_id: str | None = Header(default=None, alias="X-Workspace-ID"),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> WorkspaceContext:
    if not x_workspace_id:
        raise Forbidden("X-Workspace-ID header is required", code="workspace_required")
    try:
        ws_id = uuid.UUID(x_workspace_id)
    except ValueError as e:
        raise NotFound("Workspace not found") from e
    m = db.execute(
        select(WorkspaceMembership).where(WorkspaceMembership.workspace_id == ws_id, WorkspaceMembership.user_id == user.id)
    ).scalar_one_or_none()
    if not m:
        # Same response as a missing workspace: do not reveal existence.
        raise NotFound("Workspace not found")
    return WorkspaceContext(user=user, workspace=m.workspace, role=m.role, db=db)


def require_role(min_role: str) -> Callable[..., WorkspaceContext]:
    def dep(ctx: WorkspaceContext = Depends(workspace_context)) -> WorkspaceContext:
        if ROLE_RANK[ctx.role] < ROLE_RANK[min_role]:
            raise Forbidden(f"This action requires the '{min_role}' role or higher")
        return ctx

    return dep


Viewer = Depends(require_role("viewer"))
Member = Depends(require_role("member"))
Admin = Depends(require_role("admin"))
Owner = Depends(require_role("owner"))

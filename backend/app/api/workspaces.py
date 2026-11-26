import uuid

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.common import client_ip
from app.core.audit import audit
from app.core.deps import Admin, Owner, Viewer, WorkspaceContext, current_user
from app.core.errors import APIError, Forbidden, NotFound
from app.db import get_db
from app.models import ROLE_RANK, AuditEvent, Role, User, WorkspaceMembership
from app.services.workspaces import create_workspace

router = APIRouter(prefix="/api/workspaces", tags=["workspaces"])


class WorkspaceIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class MemberIn(BaseModel):
    email: str
    role: str = Field(pattern="^(owner|admin|member|viewer)$")


class RoleIn(BaseModel):
    role: str = Field(pattern="^(owner|admin|member|viewer)$")


@router.post("", status_code=201)
def create(body: WorkspaceIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    ws = create_workspace(db, body.name.strip(), user.id)
    audit(db, "workspace.created", workspace_id=ws.id, user_id=user.id, target_type="workspace", target_id=ws.id, ip=client_ip(request))
    db.commit()
    return {"id": ws.id, "name": ws.name, "slug": ws.slug, "role": "owner", "is_demo": False}


@router.get("/current")
def current(ctx: WorkspaceContext = Viewer):
    w = ctx.workspace
    return {"id": w.id, "name": w.name, "slug": w.slug, "is_demo": w.is_demo, "role": ctx.role, "created_at": w.created_at}


@router.patch("/current")
def rename(body: WorkspaceIn, request: Request, ctx: WorkspaceContext = Admin):
    ctx.workspace.name = body.name.strip()
    audit(ctx.db, "workspace.renamed", workspace_id=ctx.workspace_id, user_id=ctx.user.id, details={"name": body.name}, ip=client_ip(request))
    ctx.db.commit()
    return {"id": ctx.workspace.id, "name": ctx.workspace.name}


@router.get("/roles")
def roles(ctx: WorkspaceContext = Viewer):
    return [{"name": r.name, "rank": r.rank, "description": r.description, "permissions": r.permissions}
            for r in ctx.db.execute(select(Role).order_by(Role.rank.desc())).scalars()]


@router.get("/members")
def members(ctx: WorkspaceContext = Viewer):
    rows = ctx.db.execute(select(WorkspaceMembership).where(WorkspaceMembership.workspace_id == ctx.workspace_id)
                          .order_by(WorkspaceMembership.created_at)).scalars()
    return [{"id": m.id, "user_id": m.user_id, "name": m.user.name, "email": m.user.email, "role": m.role,
             "joined_at": m.created_at, "last_login_at": m.user.last_login_at, "is_you": m.user_id == ctx.user.id} for m in rows]


def _guard_role_change(ctx: WorkspaceContext, target_role: str, new_role: str | None) -> None:
    # Admins manage members/viewers/admins; only owners can grant or revoke ownership.
    if "owner" in (target_role, new_role) and ctx.role != "owner":
        raise Forbidden("Only owners can manage owners")
    if new_role and ROLE_RANK[new_role] > ROLE_RANK[ctx.role]:
        raise Forbidden("You cannot grant a role higher than your own")


@router.post("/members", status_code=201)
def add_member(body: MemberIn, request: Request, ctx: WorkspaceContext = Admin):
    _guard_role_change(ctx, body.role, body.role)
    u = ctx.db.execute(select(User).where(func.lower(User.email) == body.email.strip().lower())).scalar_one_or_none()
    if not u:
        raise NotFound("No user with that email. They need to register first.", code="user_not_found")
    exists = ctx.db.execute(select(WorkspaceMembership).where(WorkspaceMembership.workspace_id == ctx.workspace_id,
                                                              WorkspaceMembership.user_id == u.id)).scalar_one_or_none()
    if exists:
        raise APIError("User is already a member", code="already_member", status_code=409)
    m = WorkspaceMembership(workspace_id=ctx.workspace_id, user_id=u.id, role=body.role)
    ctx.db.add(m)
    audit(ctx.db, "member.added", workspace_id=ctx.workspace_id, user_id=ctx.user.id, target_type="user", target_id=u.id,
          details={"role": body.role, "email": u.email}, ip=client_ip(request))
    ctx.db.commit()
    return {"id": m.id, "user_id": u.id, "email": u.email, "role": m.role}


def _membership(ctx: WorkspaceContext, membership_id: uuid.UUID) -> WorkspaceMembership:
    m = ctx.db.get(WorkspaceMembership, membership_id)
    if not m or m.workspace_id != ctx.workspace_id:
        raise NotFound("Member not found")
    return m


def _owners(ctx: WorkspaceContext) -> int:
    return ctx.db.execute(select(func.count()).where(WorkspaceMembership.workspace_id == ctx.workspace_id,
                                                     WorkspaceMembership.role == "owner")).scalar_one()


@router.patch("/members/{membership_id}")
def change_role(membership_id: uuid.UUID, body: RoleIn, request: Request, ctx: WorkspaceContext = Admin):
    m = _membership(ctx, membership_id)
    _guard_role_change(ctx, m.role, body.role)
    if m.role == "owner" and body.role != "owner" and _owners(ctx) <= 1:
        raise APIError("A workspace must keep at least one owner", code="last_owner", status_code=409)
    old, m.role = m.role, body.role
    audit(ctx.db, "member.role_changed", workspace_id=ctx.workspace_id, user_id=ctx.user.id, target_type="user", target_id=m.user_id,
          details={"from": old, "to": body.role}, ip=client_ip(request))
    ctx.db.commit()
    return {"id": m.id, "role": m.role}


@router.delete("/members/{membership_id}", status_code=204)
def remove_member(membership_id: uuid.UUID, request: Request, ctx: WorkspaceContext = Admin):
    m = _membership(ctx, membership_id)
    _guard_role_change(ctx, m.role, None)
    if m.role == "owner" and _owners(ctx) <= 1:
        raise APIError("A workspace must keep at least one owner", code="last_owner", status_code=409)
    audit(ctx.db, "member.removed", workspace_id=ctx.workspace_id, user_id=ctx.user.id, target_type="user", target_id=m.user_id, ip=client_ip(request))
    ctx.db.delete(m)
    ctx.db.commit()


@router.get("/audit")
def audit_log(limit: int = 100, ctx: WorkspaceContext = Admin):
    rows = ctx.db.execute(select(AuditEvent, User.name).outerjoin(User, User.id == AuditEvent.user_id)
                          .where(AuditEvent.workspace_id == ctx.workspace_id).order_by(AuditEvent.created_at.desc()).limit(min(limit, 500))).all()
    return [{"id": e.id, "action": e.action, "actor": name, "target_type": e.target_type, "target_id": e.target_id,
             "details": e.details, "created_at": e.created_at} for e, name in rows]


@router.delete("/current", status_code=204)
def delete_workspace(request: Request, ctx: WorkspaceContext = Owner):
    if ctx.workspace.is_demo:
        raise Forbidden("The demo workspace cannot be deleted")
    ctx.db.delete(ctx.workspace)
    ctx.db.commit()

import re
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.common import client_ip
from app.config import get_settings
from app.core.audit import audit
from app.core.deps import current_user
from app.core.errors import APIError, Conflict, NotFound, Unauthorized
from app.core.security import COOKIE_NAME, create_token, hash_password, verify_password
from app.db import get_db
from app.models import User, Workspace, WorkspaceMembership
from app.services.workspaces import create_workspace

router = APIRouter(prefix="/api/auth", tags=["auth"])
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z0-9-]{2,}$")
DEMO_PERSONAS = {
    "owner": ("ava.chen@meridian.example", "Ava Chen", "Head of Knowledge Platform — owner; can see restricted HR & security documents"),
    "member": ("leo.park@meridian.example", "Leo Park", "Support engineer — member; cannot see restricted documents"),
    "viewer": ("maya.ross@meridian.example", "Maya Ross", "Auditor — viewer; read-only access"),
}
DEMO_PASSWORD = "nexus-demo-2026"


class RegisterIn(BaseModel):
    email: str = Field(max_length=320)
    name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=10, max_length=200)
    workspace_name: str = Field(default="", max_length=200)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        if not EMAIL.match(v):
            raise ValueError("Invalid email address")
        return v


class LoginIn(BaseModel):
    email: str
    password: str


def user_out(db: Session, u: User) -> dict:
    rows = db.execute(
        select(WorkspaceMembership).where(WorkspaceMembership.user_id == u.id).order_by(WorkspaceMembership.created_at)
    ).scalars()
    return {
        "id": u.id, "email": u.email, "name": u.name, "is_demo": u.is_demo,
        "workspaces": [{"id": m.workspace.id, "name": m.workspace.name, "slug": m.workspace.slug, "role": m.role,
                        "is_demo": m.workspace.is_demo} for m in rows],
    }


def _session(response: Response, u: User) -> str:
    token = create_token(u.id)
    s = get_settings()
    response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="strict", secure=s.cookie_secure,
                        max_age=s.jwt_ttl_minutes * 60, path="/")
    return token


@router.post("/register", status_code=201)
def register(body: RegisterIn, response: Response, request: Request, db: Session = Depends(get_db)):
    if db.execute(select(User).where(func.lower(User.email) == body.email)).scalar_one_or_none():
        raise Conflict("An account with this email already exists", code="email_taken")
    u = User(email=body.email, name=body.name.strip(), password_hash=hash_password(body.password))
    db.add(u)
    db.flush()
    ws = create_workspace(db, body.workspace_name.strip() or f"{u.name.split()[0]}'s workspace", u.id)
    audit(db, "user.registered", workspace_id=ws.id, user_id=u.id, target_type="user", target_id=u.id, ip=client_ip(request))
    db.commit()
    token = _session(response, u)
    return {"user": user_out(db, u), "token": token}


@router.post("/login")
def login(body: LoginIn, response: Response, request: Request, db: Session = Depends(get_db)):
    u = db.execute(select(User).where(func.lower(User.email) == body.email.strip().lower())).scalar_one_or_none()
    if not u or not verify_password(body.password, u.password_hash):
        raise Unauthorized("Incorrect email or password", code="invalid_credentials")
    u.last_login_at = datetime.now(UTC)
    audit(db, "user.login", user_id=u.id, ip=client_ip(request))
    db.commit()
    token = _session(response, u)
    return {"user": user_out(db, u), "token": token}


@router.get("/demo")
def demo_info(db: Session = Depends(get_db)):
    ws = db.execute(select(Workspace).where(Workspace.is_demo.is_(True))).scalars().first()
    return {
        "enabled": get_settings().demo_mode and ws is not None,
        "workspace": ws.name if ws else None,
        "password": DEMO_PASSWORD,
        "personas": [{"key": k, "email": e, "name": n, "description": d} for k, (e, n, d) in DEMO_PERSONAS.items()],
    }


@router.post("/demo/{persona}")
def demo_login(persona: str, response: Response, request: Request, db: Session = Depends(get_db)):
    if not get_settings().demo_mode:
        raise APIError("Demo mode is disabled", code="demo_disabled", status_code=403)
    if persona not in DEMO_PERSONAS:
        raise NotFound("Unknown demo persona")
    u = db.execute(select(User).where(User.email == DEMO_PERSONAS[persona][0])).scalar_one_or_none()
    if not u:
        raise NotFound("Demo data has not been seeded. Run: python -m app.seed.seed")
    u.last_login_at = datetime.now(UTC)
    audit(db, "user.demo_login", user_id=u.id, details={"persona": persona}, ip=client_ip(request))
    db.commit()
    token = _session(response, u)
    return {"user": user_out(db, u), "token": token}


@router.post("/logout", status_code=204)
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/")


@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return user_out(db, user)

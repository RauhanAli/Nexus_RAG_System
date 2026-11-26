import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditEvent


def audit(
    db: Session,
    action: str,
    *,
    workspace_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
    target_type: str | None = None,
    target_id: Any = None,
    details: dict | None = None,
    ip: str | None = None,
) -> None:
    db.add(
        AuditEvent(
            workspace_id=workspace_id,
            user_id=user_id,
            action=action,
            target_type=target_type,
            target_id=str(target_id) if target_id is not None else None,
            details=details or {},
            ip_address=ip,
        )
    )

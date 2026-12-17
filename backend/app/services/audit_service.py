import uuid
from fastapi import Request
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog


def record_audit_log(
    db: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | None = None,
    actor_user_id: uuid.UUID | None = None,
    actor_role: str | None = None,
    metadata: dict | None = None,
    request: Request | None = None,
) -> AuditLog:
    """Create and stage an immutable audit log record."""
    ip_address = request.client.host if request and request.client else None
    user_agent = request.headers.get("user-agent", "")[:255] if request else None

    entry = AuditLog(
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        ip_address=ip_address,
        user_agent=user_agent or None,
        metadata_json=metadata,
    )
    db.add(entry)
    return entry

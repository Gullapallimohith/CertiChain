from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_institution, require_roles
from app.database.session import get_db
from app.models.audit_log import AuditLog
from app.models.enums import UserRole
from app.models.institution import Institution
from app.models.user import User
from app.schemas.domain import AuditLogRead

router = APIRouter(prefix="/audit-logs", tags=["Audit Logs"])


@router.get("", response_model=list[AuditLogRead])
def list_platform_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> list[AuditLog]:
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
    return list(db.scalars(stmt))


@router.get("/institution", response_model=list[AuditLogRead])
def list_institution_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    institution: Institution = Depends(get_current_institution),
    db: Session = Depends(get_db),
) -> list[AuditLog]:
    stmt = (
        select(AuditLog)
        .where(
            (AuditLog.actor_user_id == current_user.id) | (AuditLog.entity_id == institution.id)
        )
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
    )
    return list(db.scalars(stmt))

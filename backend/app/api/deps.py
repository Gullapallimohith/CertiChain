import uuid
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import ExpiredSignatureError, InvalidTokenError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.database.session import get_db
from app.models.enums import InstitutionStatus, RepresentativeInvitationStatus, UserRole
from app.models.institution import Institution, InstitutionRepresentative
from app.models.user import RevokedToken, User
from app.services.audit_service import record_audit_log

bearer_scheme = HTTPBearer(auto_error=False)


def get_token_payload(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> dict:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
        )

    try:
        payload = decode_access_token(credentials.credentials)
    except ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token has expired.",
        ) from exc
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        ) from exc

    jti = payload.get("jti")
    if not jti or db.scalar(select(RevokedToken).where(RevokedToken.jti == jti)):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked or is invalid.",
        )
    return payload


def get_current_user(
    payload: dict = Depends(get_token_payload),
    db: Session = Depends(get_db),
) -> User:
    sub = payload.get("sub")
    if not sub:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject.")

    try:
        user_id = uuid.UUID(sub)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed token subject.") from exc

    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive.",
        )

    token_tv = int(payload.get("tv", 1))
    if token_tv != user.token_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been invalidated. Please sign in again.",
        )

    if user.role == UserRole.INSTITUTION:
        owns_inst = db.scalar(select(Institution.id).where(Institution.owner_user_id == user.id))
        if not owns_inst:
            active_rep = db.scalar(
                select(InstitutionRepresentative.id).where(
                    InstitutionRepresentative.user_id == user.id,
                    InstitutionRepresentative.is_active.is_(True),
                    InstitutionRepresentative.invitation_status == RepresentativeInvitationStatus.ACTIVE,
                )
            )
            if not active_rep:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Institution representative access is deactivated or pending.",
                )
    return user


def require_roles(*allowed_roles: UserRole):
    def role_dependency(
        request: Request,
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if current_user.role not in allowed_roles:
            record_audit_log(
                db,
                action="UNAUTHORIZED_ROLE_ACCESS_ATTEMPT",
                entity_type="endpoint",
                actor_user_id=current_user.id,
                actor_role=current_user.role.value,
                metadata={
                    "path": str(request.url.path),
                    "method": request.method,
                    "required_roles": [r.value for r in allowed_roles],
                },
                request=request,
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role permissions for this operation.",
            )
        return current_user

    return role_dependency


def get_current_institution(
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> Institution:
    institution = db.scalar(select(Institution).where(Institution.owner_user_id == current_user.id))
    if institution:
        return institution

    active_rep = db.scalar(
        select(InstitutionRepresentative).where(
            InstitutionRepresentative.user_id == current_user.id,
            InstitutionRepresentative.is_active.is_(True),
            InstitutionRepresentative.invitation_status == RepresentativeInvitationStatus.ACTIVE,
        )
    )
    if active_rep:
        linked_inst = db.get(Institution, active_rep.institution_id)
        if linked_inst:
            return linked_inst

    inactive_rep = db.scalar(
        select(InstitutionRepresentative).where(InstitutionRepresentative.user_id == current_user.id)
    )
    if inactive_rep:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your institution representative access is deactivated or pending activation.",
        )

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="No institution profile associated with this account.",
    )


def require_approved_institution(
    institution: Institution = Depends(get_current_institution),
) -> Institution:
    if institution.status != InstitutionStatus.APPROVED or not institution.can_issue_certificates:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Institution status is {institution.status.value}. "
                "Only APPROVED institutions are permitted to issue new certificates."
            ),
        )
    return institution

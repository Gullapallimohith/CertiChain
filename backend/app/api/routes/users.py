import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.database.session import get_db
from app.i18n.languages import get_language_meta, is_supported_language, normalize_language_code
from app.i18n.themes import is_supported_theme, normalize_theme_mode
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.user import (
    LanguageMetaRead,
    UserPreferencesRead,
    UserPreferencesUpdate,
    UserRead,
    UserStatusUpdate,
    UserUpdateMe,
)
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me", response_model=UserRead)
def read_own_profile(current_user: User = Depends(get_current_user)) -> User:
    return current_user


@router.patch("/me", response_model=UserRead)
def update_own_profile(
    payload: UserUpdateMe,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    current_user.full_name = payload.full_name.strip()
    if payload.preferred_language:
        current_user.preferred_language = normalize_language_code(payload.preferred_language)
    if payload.preferred_theme:
        current_user.preferred_theme = normalize_theme_mode(payload.preferred_theme)
    record_audit_log(
        db,
        action="USER_PROFILE_UPDATED",
        entity_type="user",
        entity_id=current_user.id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        request=request,
    )
    db.commit()
    db.refresh(current_user)
    return current_user


@router.get("/me/preferences", response_model=UserPreferencesRead)
def read_own_preferences(current_user: User = Depends(get_current_user)) -> UserPreferencesRead:
    lang = normalize_language_code(current_user.preferred_language)
    theme = normalize_theme_mode(getattr(current_user, "preferred_theme", None))
    return UserPreferencesRead(
        preferred_language=lang,
        preferred_theme=theme,
        language_meta=LanguageMetaRead(**get_language_meta(lang)),
    )


@router.patch("/me/preferences", response_model=UserPreferencesRead)
def update_own_preferences(
    payload: UserPreferencesUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserPreferencesRead:
    previous_lang = normalize_language_code(current_user.preferred_language)
    previous_theme = normalize_theme_mode(getattr(current_user, "preferred_theme", None))
    new_lang = previous_lang
    new_theme = previous_theme

    if payload.preferred_language is not None:
        if not is_supported_language(payload.preferred_language):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported language preference selected.",
            )
        new_lang = normalize_language_code(payload.preferred_language)
        current_user.preferred_language = new_lang

    if payload.preferred_theme is not None:
        if not is_supported_theme(payload.preferred_theme):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported theme preference selected.",
            )
        new_theme = normalize_theme_mode(payload.preferred_theme)
        current_user.preferred_theme = new_theme

    if payload.preferred_language is not None and payload.preferred_theme is None:
        audit_action = "USER_LANGUAGE_UPDATED"
    elif payload.preferred_theme is not None and payload.preferred_language is None:
        audit_action = "USER_THEME_UPDATED"
    else:
        audit_action = "USER_PREFERENCES_UPDATED"

    record_audit_log(
        db,
        action=audit_action,
        entity_type="user",
        entity_id=current_user.id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        metadata={
            "previous_language": previous_lang,
            "preferred_language": new_lang,
            "previous_theme": previous_theme,
            "preferred_theme": new_theme,
        },
        request=request,
    )
    db.commit()
    db.refresh(current_user)
    return UserPreferencesRead(
        preferred_language=new_lang,
        preferred_theme=new_theme,
        language_meta=LanguageMetaRead(**get_language_meta(new_lang)),
    )


@router.get("", response_model=list[UserRead])
def list_users(
    role: UserRole | None = Query(default=None),
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> list[User]:
    stmt = select(User).order_by(User.created_at.desc())
    if role:
        stmt = stmt.where(User.role == role)
    return list(db.scalars(stmt))


@router.patch("/{user_id}/status", response_model=UserRead)
def update_user_status(
    user_id: uuid.UUID,
    payload: UserStatusUpdate,
    request: Request,
    admin_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> User:
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    if target.id == admin_user.id and not payload.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Super Admin cannot deactivate their own account.",
        )

    target.is_active = payload.is_active
    record_audit_log(
        db,
        action="USER_STATUS_CHANGED",
        entity_type="user",
        entity_id=target.id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.value,
        metadata={"is_active": payload.is_active, "reason": payload.reason},
        request=request,
    )
    db.commit()
    db.refresh(target)
    return target

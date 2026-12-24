import uuid
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.i18n.translator import localize_notification_for_type, resolve_request_language
from app.models.notification import Notification
from app.models.user import User
from app.schemas.notification import NotificationListResponse, NotificationRead
from app.services.notification_service import mark_notification_read

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=NotificationListResponse)
def list_my_notifications(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationListResponse:
    lang = resolve_request_language(request, current_user=current_user)
    items = list(
        db.scalars(
            select(Notification)
            .where(Notification.user_id == current_user.id)
            .order_by(Notification.created_at.desc())
            .limit(50)
        )
    )
    unread_count = sum(1 for item in items if not item.is_read)
    serialized = []
    for item in items:
        dto = NotificationRead.model_validate(item)
        if lang != "en":
            loc_title, loc_message = localize_notification_for_type(
                item.notification_type,
                lang=lang,
                fallback_title=dto.title,
                fallback_message=dto.message,
            )
            dto.title = loc_title
            dto.message = loc_message
        serialized.append(dto)
    return NotificationListResponse(
        unread_count=unread_count,
        items=serialized,
    )


@router.patch("/{notification_id}/read", response_model=NotificationRead)
def mark_one_read(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Notification:
    notif = db.get(Notification, notification_id)
    if not notif:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    if notif.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot modify another user's notifications.",
        )
    return mark_notification_read(db, notif)


@router.post("/read-all")
def mark_all_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    unread = list(
        db.scalars(
            select(Notification).where(
                Notification.user_id == current_user.id,
                Notification.is_read.is_(False),
            )
        )
    )
    for item in unread:
        mark_notification_read(db, item)
    return {"marked_read": len(unread)}

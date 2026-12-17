from datetime import datetime, timezone
import uuid
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import NotificationType, UserRole
from app.models.institution import Institution, InstitutionRepresentative
from app.models.notification import Notification
from app.models.user import User


def create_notification(
    db: Session,
    *,
    user_id: uuid.UUID,
    notification_type: NotificationType,
    title: str,
    message: str,
    institution_id: uuid.UUID | None = None,
) -> Notification:
    notif = Notification(
        user_id=user_id,
        institution_id=institution_id,
        notification_type=notification_type,
        title=title[:200],
        message=message,
        is_read=False,
    )
    db.add(notif)
    return notif


def notify_institution_stakeholders(
    db: Session,
    *,
    institution: Institution,
    notification_type: NotificationType,
    title: str,
    message: str,
) -> list[Notification]:
    """Notify the institution owner and any active linked representatives."""
    recipient_ids: set[uuid.UUID] = {institution.owner_user_id}
    reps = list(
        db.scalars(
            select(InstitutionRepresentative).where(
                InstitutionRepresentative.institution_id == institution.id,
                InstitutionRepresentative.is_active.is_(True),
                InstitutionRepresentative.user_id.is_not(None),
            )
        )
    )
    for rep in reps:
        if rep.user_id:
            recipient_ids.add(rep.user_id)

    created = []
    for uid in recipient_ids:
        created.append(
            create_notification(
                db,
                user_id=uid,
                institution_id=institution.id,
                notification_type=notification_type,
                title=title,
                message=message,
            )
        )
    return created


def notify_super_admins(
    db: Session,
    *,
    notification_type: NotificationType,
    title: str,
    message: str,
    institution_id: uuid.UUID | None = None,
) -> list[Notification]:
    admins = list(
        db.scalars(
            select(User).where(User.role == UserRole.SUPER_ADMIN, User.is_active.is_(True))
        )
    )
    return [
        create_notification(
            db,
            user_id=admin.id,
            institution_id=institution_id,
            notification_type=notification_type,
            title=title,
            message=message,
        )
        for admin in admins
    ]


def mark_notification_read(db: Session, notification: Notification) -> Notification:
    if not notification.is_read:
        notification.is_read = True
        notification.read_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(notification)
    return notification

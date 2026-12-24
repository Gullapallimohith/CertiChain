from datetime import datetime, timezone
import uuid
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.i18n.languages import normalize_language_code
from app.i18n.translator import get_email_localized_chrome, localize_notification_for_type
from app.models.enums import NotificationType, UserRole
from app.models.institution import Institution, InstitutionRepresentative
from app.models.notification import Notification
from app.models.user import User
from app.services.email_service import queue_email

EMAIL_NOTIFICATION_TYPES = {
    NotificationType.APPROVED,
    NotificationType.REJECTED,
    NotificationType.SUSPENDED,
    NotificationType.REACTIVATED,
    NotificationType.DOCUMENTS_REQUESTED,
    NotificationType.REPRESENTATIVE_INVITATION,
    NotificationType.STUDENT_ACCOUNT_INVITATION,
    NotificationType.CERTIFICATE_AVAILABLE,
    NotificationType.CERTIFICATE_BLOCKCHAIN_REGISTERED,
    NotificationType.CERTIFICATE_REPLACED,
    NotificationType.LEGACY_INSTITUTION_VERIFIED,
    NotificationType.LEGACY_REQUEST_REJECTED,
    NotificationType.LEGACY_ADDITIONAL_INFO_REQUIRED,
    NotificationType.LEGACY_BLOCKCHAIN_REGISTERED,
    NotificationType.REVOCATION_CONFIRMED,
}


def create_notification(
    db: Session,
    *,
    user_id: uuid.UUID,
    notification_type: NotificationType,
    title: str,
    message: str,
    institution_id: uuid.UUID | None = None,
) -> Notification:
    recipient = db.get(User, user_id)
    recipient_lang = normalize_language_code(recipient.preferred_language if recipient else "en")
    loc_title, loc_message = localize_notification_for_type(
        notification_type,
        lang=recipient_lang,
        fallback_title=title,
        fallback_message=message,
    )

    notif = Notification(
        user_id=user_id,
        institution_id=institution_id,
        notification_type=notification_type,
        title=loc_title[:200],
        message=loc_message,
        is_read=False,
    )
    db.add(notif)

    if settings.EMAIL_ENABLED and notification_type in EMAIL_NOTIFICATION_TYPES:
        if recipient and recipient.is_active and recipient.email:
            chrome = get_email_localized_chrome(
                recipient_lang,
                recipient_name=recipient.full_name,
                action_title=loc_title,
            )
            queue_email(
                db,
                recipient_email=recipient.email,
                subject=chrome["subject"],
                template_name=notification_type.value.lower(),
                greeting=chrome["greeting"],
                body_lines=[loc_message],
                cta_label=chrome["cta_label"],
                cta_url=f"{settings.FRONTEND_BASE_URL.rstrip('/')}/login",
                related_entity_type="notification",
                related_entity_id=institution_id or user_id,
                lang=recipient_lang,
            )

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

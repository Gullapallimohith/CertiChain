from datetime import datetime, timezone
import uuid
from fastapi import HTTPException, Request, status
from sqlalchemy.orm import Session

from app.models.enums import InstitutionStatus, NotificationType
from app.models.institution import Institution, InstitutionVerificationHistory
from app.models.user import User
from app.schemas.institution import InstitutionResubmitRequest
from app.services.audit_service import record_audit_log
from app.services.notification_service import notify_institution_stakeholders, notify_super_admins


def get_institution_or_404(db: Session, institution_id: uuid.UUID) -> Institution:
    inst = db.get(Institution, institution_id)
    if not inst:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Institution not found.")
    return inst


def transition_institution_status(
    db: Session,
    *,
    institution: Institution,
    target_status: InstitutionStatus,
    admin_user: User,
    reason: str | None = None,
    request: Request | None = None,
) -> Institution:
    previous_status = institution.status

    allowed_transitions = {
        InstitutionStatus.UNDER_REVIEW: {InstitutionStatus.PENDING, InstitutionStatus.REJECTED},
        InstitutionStatus.APPROVED: {
            InstitutionStatus.PENDING,
            InstitutionStatus.UNDER_REVIEW,
            InstitutionStatus.SUSPENDED,
        },
        InstitutionStatus.REJECTED: {InstitutionStatus.PENDING, InstitutionStatus.UNDER_REVIEW},
        InstitutionStatus.SUSPENDED: {InstitutionStatus.APPROVED},
    }

    valid_sources = allowed_transitions.get(target_status, set())
    if previous_status not in valid_sources:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot transition institution from {previous_status.value} to {target_status.value}.",
        )

    now = datetime.now(timezone.utc)
    institution.status = target_status
    institution.can_issue_certificates = target_status == InstitutionStatus.APPROVED
    institution.correction_requested = False
    institution.status_reason = reason
    institution.reviewed_by = admin_user.id
    institution.reviewed_at = now

    is_reactivation = previous_status == InstitutionStatus.SUSPENDED and target_status == InstitutionStatus.APPROVED

    action_map = {
        InstitutionStatus.UNDER_REVIEW: "INSTITUTION_UNDER_REVIEW",
        InstitutionStatus.APPROVED: "INSTITUTION_REACTIVATED" if is_reactivation else "INSTITUTION_APPROVED",
        InstitutionStatus.REJECTED: "INSTITUTION_REJECTED",
        InstitutionStatus.SUSPENDED: "INSTITUTION_SUSPENDED",
    }
    history_action_map = {
        InstitutionStatus.UNDER_REVIEW: "UNDER_REVIEW",
        InstitutionStatus.APPROVED: "REACTIVATED" if is_reactivation else "APPROVED",
        InstitutionStatus.REJECTED: "REJECTED",
        InstitutionStatus.SUSPENDED: "SUSPENDED",
    }
    notif_map = {
        InstitutionStatus.UNDER_REVIEW: (
            NotificationType.UNDER_REVIEW,
            "Application Under Review",
            f"Your institution application for {institution.name} is now under review by a Super Admin.",
        ),
        InstitutionStatus.APPROVED: (
            NotificationType.REACTIVATED if is_reactivation else NotificationType.APPROVED,
            "Institution Reactivated" if is_reactivation else "Institution Approved",
            (
                f"{institution.name} has been reactivated on CertiChain."
                if is_reactivation
                else f"{institution.name} is now approved for CertiChain platform operations."
            ),
        ),
        InstitutionStatus.REJECTED: (
            NotificationType.REJECTED,
            "Institution Application Rejected",
            f"Your application for {institution.name} was rejected. Reason: {reason or 'See remarks.'}",
        ),
        InstitutionStatus.SUSPENDED: (
            NotificationType.SUSPENDED,
            "Institution Suspended",
            f"{institution.name} has been suspended from issuing new certificates. Reason: {reason or 'Compliance hold.'}",
        ),
    }

    db.add(
        InstitutionVerificationHistory(
            institution_id=institution.id,
            previous_status=previous_status.value,
            new_status=target_status.value,
            action_type=history_action_map[target_status],
            actor_user_id=admin_user.id,
            actor_name=admin_user.full_name,
            remarks=reason,
        )
    )

    notif_type, notif_title, notif_msg = notif_map[target_status]
    notify_institution_stakeholders(
        db,
        institution=institution,
        notification_type=notif_type,
        title=notif_title,
        message=notif_msg,
    )

    record_audit_log(
        db,
        action=action_map[target_status],
        entity_type="institution",
        entity_id=institution.id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.value,
        metadata={
            "institution_id": str(institution.id),
            "previous_status": previous_status.value,
            "new_status": target_status.value,
            "can_issue_certificates": institution.can_issue_certificates,
            "reason": reason,
        },
        request=request,
    )
    db.commit()
    db.refresh(institution)
    return institution


def request_institution_corrections(
    db: Session,
    *,
    institution: Institution,
    admin_user: User,
    remarks: str,
    request: Request | None = None,
) -> Institution:
    if institution.status not in (InstitutionStatus.PENDING, InstitutionStatus.UNDER_REVIEW):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot request corrections when status is {institution.status.value}.",
        )

    previous_status = institution.status
    institution.status = InstitutionStatus.UNDER_REVIEW
    institution.can_issue_certificates = False
    institution.correction_requested = True
    institution.status_reason = remarks
    institution.reviewed_by = admin_user.id
    institution.reviewed_at = datetime.now(timezone.utc)

    db.add(
        InstitutionVerificationHistory(
            institution_id=institution.id,
            previous_status=previous_status.value,
            new_status=InstitutionStatus.UNDER_REVIEW.value,
            action_type="CORRECTIONS_REQUESTED",
            actor_user_id=admin_user.id,
            actor_name=admin_user.full_name,
            remarks=remarks,
        )
    )
    notify_institution_stakeholders(
        db,
        institution=institution,
        notification_type=NotificationType.DOCUMENTS_REQUESTED,
        title="Additional Information / Corrections Requested",
        message=f"Super Admin requested updates for {institution.name}: {remarks}",
    )
    record_audit_log(
        db,
        action="INSTITUTION_CORRECTIONS_REQUESTED",
        entity_type="institution",
        entity_id=institution.id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.value,
        metadata={"institution_id": str(institution.id), "remarks": remarks},
        request=request,
    )
    db.commit()
    db.refresh(institution)
    return institution


def resubmit_institution_application(
    db: Session,
    *,
    institution: Institution,
    actor_user: User,
    payload: InstitutionResubmitRequest,
    request: Request | None = None,
) -> Institution:
    can_resubmit = institution.status == InstitutionStatus.REJECTED or (
        institution.status == InstitutionStatus.UNDER_REVIEW and institution.correction_requested
    )
    if not can_resubmit:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Resubmission is only permitted for REJECTED applications or when corrections were requested.",
        )

    previous_status = institution.status
    if payload.institution_name is not None:
        institution.name = payload.institution_name.strip()
    if payload.affiliated_university is not None:
        institution.affiliated_university = payload.affiliated_university.strip()
    if payload.year_of_establishment is not None:
        institution.year_of_establishment = payload.year_of_establishment
    if payload.official_email is not None:
        institution.official_email = payload.official_email.strip().lower()
    if payload.contact_number is not None:
        institution.contact_number = payload.contact_number.strip()
    if payload.accreditation_details is not None:
        institution.accreditation_details = payload.accreditation_details.strip()
    if payload.address_line is not None:
        institution.address_line = payload.address_line.strip()
    if payload.city is not None:
        institution.city = payload.city.strip()
    if payload.state is not None:
        institution.state = payload.state.strip()
    if payload.country is not None:
        institution.country = payload.country.strip()
    if payload.postal_code is not None:
        institution.postal_code = payload.postal_code.strip()
    if payload.website_url is not None:
        institution.website_url = payload.website_url.strip()

    institution.status = InstitutionStatus.PENDING
    institution.can_issue_certificates = False
    institution.correction_requested = False
    institution.status_reason = payload.resubmission_notes.strip()

    db.add(
        InstitutionVerificationHistory(
            institution_id=institution.id,
            previous_status=previous_status.value,
            new_status=InstitutionStatus.PENDING.value,
            action_type="RESUBMITTED",
            actor_user_id=actor_user.id,
            actor_name=actor_user.full_name,
            remarks=payload.resubmission_notes.strip(),
        )
    )
    notify_super_admins(
        db,
        notification_type=NotificationType.REGISTRATION_SUBMITTED,
        title="Institution Application Resubmitted",
        message=f"{institution.name} corrected and resubmitted their application for review.",
        institution_id=institution.id,
    )
    record_audit_log(
        db,
        action="INSTITUTION_RESUBMITTED",
        entity_type="institution",
        entity_id=institution.id,
        actor_user_id=actor_user.id,
        actor_role=actor_user.role.value,
        metadata={
            "institution_id": str(institution.id),
            "previous_status": previous_status.value,
            "notes": payload.resubmission_notes.strip(),
        },
        request=request,
    )
    db.commit()
    db.refresh(institution)
    return institution

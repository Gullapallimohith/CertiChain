from datetime import datetime, timezone
import hashlib
from pathlib import Path
import secrets
import uuid
from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.certificate import Certificate
from app.models.enums import (
    CertificateStatus,
    CertificateType,
    CredentialOrigin,
    NotificationType,
)
from app.models.institution import Institution
from app.models.student import Student
from app.models.user import User
from app.schemas.certificate import (
    CertificateDetailRead,
    CertificateDraftCreate,
    CertificateDraftUpdate,
    CertificateReplaceRequest,
)
from app.services.audit_service import record_audit_log
from app.services.notification_service import create_notification
from app.services.pdf_certificate_service import (
    CERTIFICATE_TEMPLATES,
    compute_sha256_hex,
    render_certificate_pdf_bytes,
)
from app.services.qr_service import generate_qr_png_bytes
from app.services.storage_service import resolve_stored_document_path, write_private_bytes

CERT_TYPE_LABELS = {
    CertificateType.DEGREE: "Degree Certificate",
    CertificateType.PROVISIONAL: "Provisional Certificate",
    CertificateType.COURSE_COMPLETION: "Course Completion Certificate",
    CertificateType.DIPLOMA: "Diploma Certificate",
    CertificateType.INTERNSHIP: "Internship Certificate",
    CertificateType.PARTICIPATION: "Participation Certificate",
    CertificateType.ACHIEVEMENT: "Achievement Certificate",
    CertificateType.ACADEMIC_TRANSCRIPT: "Academic Transcript",
    CertificateType.CUSTOM: "Official Certificate",
    CertificateType.ACADEMIC: "Academic Certificate",
    CertificateType.TRAINING: "Training Certificate",
}


def generate_unique_certificate_code(db: Session, institution_code: str, year: int) -> str:
    clean_inst = "".join(ch for ch in institution_code.upper() if ch.isalnum())[:8] or "INST"
    for _ in range(10):
        candidate = f"CC-{year}-{clean_inst}-{secrets.token_hex(4).upper()}"
        if not db.scalar(select(Certificate.id).where(Certificate.certificate_code == candidate)):
            return candidate
    raise HTTPException(status_code=500, detail="Could not generate unique certificate identifier.")


def build_verification_url(certificate_code: str) -> str:
    base = settings.FRONTEND_BASE_URL.rstrip("/")
    return f"{base}/verify/{certificate_code}"


def _optional_asset_path(rel_path: str | None) -> Path | None:
    if not rel_path:
        return None
    try:
        return resolve_stored_document_path(rel_path)
    except HTTPException:
        return None


def _finalize_certificate_artifacts(
    db: Session,
    *,
    cert: Certificate,
    institution: Institution,
    student: Student,
    actor_user: User,
    request: Request | None = None,
) -> Certificate:
    if cert.status != CertificateStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Certificate in status {cert.status.value} cannot be re-generated. Use replacement workflow for corrections.",
        )

    qr_bytes = generate_qr_png_bytes(cert.verification_url)
    qr_rel = Path("certificates") / str(institution.id) / f"{cert.certificate_code}.png"
    write_private_bytes(relative_path=qr_rel, content=qr_bytes, overwrite=False)

    location = ", ".join(p for p in (institution.city, institution.state, institution.country) if p)
    pdf_bytes = render_certificate_pdf_bytes(
        template_id=cert.template_id,
        orientation=cert.orientation,
        accent_color_hex=cert.accent_color,
        institution_name=institution.name,
        institution_location=location,
        certificate_title=cert.certificate_title or CERT_TYPE_LABELS.get(cert.certificate_type, "Certificate"),
        certificate_type_label=CERT_TYPE_LABELS.get(cert.certificate_type, cert.certificate_type.value),
        student_name=student.full_name,
        registration_number=student.registration_number,
        degree_or_course=cert.degree_or_course,
        department=cert.department,
        graduation_year=cert.graduation_year,
        issue_date_str=cert.issue_date.isoformat(),
        certificate_code=cert.certificate_code,
        signatory_name=cert.signatory_name or "Authorized Signatory",
        signatory_designation=cert.signatory_designation or "Registrar",
        achievement_details=cert.achievement_details,
        qr_png_bytes=qr_bytes,
        logo_path=_optional_asset_path(institution.logo_storage_path),
        seal_path=_optional_asset_path(institution.seal_storage_path),
        signature_path=_optional_asset_path(institution.signature_storage_path),
        is_draft_watermark=False,
    )

    sha256_hex = compute_sha256_hex(pdf_bytes)
    pdf_rel = Path("certificates") / str(institution.id) / f"{cert.certificate_code}.pdf"
    write_private_bytes(relative_path=pdf_rel, content=pdf_bytes, overwrite=False)

    now = datetime.now(timezone.utc)
    cert.document_hash_sha256 = sha256_hex
    cert.file_size_bytes = len(pdf_bytes)
    cert.pdf_storage_path = pdf_rel.as_posix()
    cert.qr_storage_path = qr_rel.as_posix()
    cert.generated_at = now
    cert.status = CertificateStatus.PENDING_BLOCKCHAIN_REGISTRATION

    record_audit_log(
        db,
        action="CERTIFICATE_GENERATED",
        entity_type="certificate",
        entity_id=cert.id,
        actor_user_id=actor_user.id,
        actor_role=actor_user.role.value,
        metadata={
            "institution_id": str(institution.id),
            "student_id": str(student.id),
            "certificate_code": cert.certificate_code,
            "template_id": cert.template_id,
            "file_size_bytes": cert.file_size_bytes,
        },
        request=request,
    )
    record_audit_log(
        db,
        action="CERTIFICATE_HASH_GENERATED",
        entity_type="certificate",
        entity_id=cert.id,
        actor_user_id=actor_user.id,
        actor_role=actor_user.role.value,
        metadata={"document_hash_sha256": sha256_hex},
        request=request,
    )

    if student.user_id:
        create_notification(
            db,
            user_id=student.user_id,
            institution_id=institution.id,
            notification_type=NotificationType.CERTIFICATE_GENERATED,
            title="New Certificate Generated",
            message=f"{institution.name} generated your {cert.certificate_title or cert.degree_or_course} ({cert.certificate_code}).",
        )
        create_notification(
            db,
            user_id=student.user_id,
            institution_id=institution.id,
            notification_type=NotificationType.CERTIFICATE_AVAILABLE,
            title="Certificate PDF Available for Download",
            message=f"Certificate {cert.certificate_code} is ready for preview and download in your Student Portal.",
        )

    return cert


def render_draft_preview_pdf_bytes(
    *,
    cert: Certificate,
    institution: Institution,
    student: Student,
) -> bytes:
    if cert.status != CertificateStatus.DRAFT:
        path = resolve_stored_document_path(cert.pdf_storage_path)
        return path.read_bytes()

    qr_bytes = generate_qr_png_bytes(cert.verification_url)
    location = ", ".join(p for p in (institution.city, institution.state, institution.country) if p)
    return render_certificate_pdf_bytes(
        template_id=cert.template_id,
        orientation=cert.orientation,
        accent_color_hex=cert.accent_color,
        institution_name=institution.name,
        institution_location=location,
        certificate_title=cert.certificate_title or CERT_TYPE_LABELS.get(cert.certificate_type, "Certificate"),
        certificate_type_label=CERT_TYPE_LABELS.get(cert.certificate_type, cert.certificate_type.value),
        student_name=student.full_name,
        registration_number=student.registration_number,
        degree_or_course=cert.degree_or_course,
        department=cert.department,
        graduation_year=cert.graduation_year,
        issue_date_str=cert.issue_date.isoformat(),
        certificate_code=cert.certificate_code,
        signatory_name=cert.signatory_name or "Authorized Signatory",
        signatory_designation=cert.signatory_designation or "Registrar",
        achievement_details=cert.achievement_details,
        qr_png_bytes=qr_bytes,
        logo_path=_optional_asset_path(institution.logo_storage_path),
        seal_path=_optional_asset_path(institution.seal_storage_path),
        signature_path=_optional_asset_path(institution.signature_storage_path),
        is_draft_watermark=True,
    )


def create_certificate_record(
    db: Session,
    *,
    institution: Institution,
    actor_user: User,
    payload: CertificateDraftCreate,
    request: Request | None = None,
) -> Certificate:
    if payload.template_id not in CERTIFICATE_TEMPLATES:
        raise HTTPException(status_code=400, detail=f"Unknown template_id '{payload.template_id}'.")

    student = db.get(Student, payload.student_id)
    if not student or student.institution_id != institution.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student not found within your institution.",
        )

    existing_active = db.scalar(
        select(Certificate).where(
            Certificate.institution_id == institution.id,
            Certificate.student_id == student.id,
            Certificate.certificate_type == payload.certificate_type,
            Certificate.degree_or_course == payload.degree_or_course.strip(),
            Certificate.graduation_year == payload.graduation_year,
            Certificate.is_superseded.is_(False),
        )
    )
    if existing_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An active certificate with the same student, type, program, and graduation year already exists.",
        )

    cert_code = generate_unique_certificate_code(db, institution.institution_code, payload.graduation_year)
    verification_url = build_verification_url(cert_code)
    template_meta = CERTIFICATE_TEMPLATES[payload.template_id]

    placeholder_hash = hashlib.sha256(f"DRAFT:{uuid.uuid4()}:{cert_code}".encode("utf-8")).hexdigest()
    cert = Certificate(
        certificate_code=cert_code,
        institution_id=institution.id,
        student_id=student.id,
        issued_by_user_id=actor_user.id,
        certificate_type=payload.certificate_type,
        credential_origin=CredentialOrigin.BLOCKCHAIN_ISSUED,
        certificate_title=payload.certificate_title.strip(),
        degree_or_course=payload.degree_or_course.strip(),
        department=payload.department.strip(),
        graduation_year=payload.graduation_year,
        issue_date=payload.issue_date,
        signatory_name=payload.signatory_name.strip(),
        signatory_designation=payload.signatory_designation.strip(),
        achievement_details=payload.achievement_details.strip() if payload.achievement_details else None,
        template_id=payload.template_id,
        template_version=template_meta.version,
        orientation=payload.orientation,
        accent_color=payload.accent_color,
        document_hash_sha256=placeholder_hash,
        pdf_storage_path="",
        qr_storage_path="",
        verification_url=verification_url,
        status=CertificateStatus.DRAFT,
        version=1,
        is_superseded=False,
        on_chain_anchored=False,
    )
    db.add(cert)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate certificate prevented by database constraint.",
        ) from exc

    record_audit_log(
        db,
        action="CERTIFICATE_DRAFT_CREATED",
        entity_type="certificate",
        entity_id=cert.id,
        actor_user_id=actor_user.id,
        actor_role=actor_user.role.value,
        metadata={
            "institution_id": str(institution.id),
            "student_id": str(student.id),
            "certificate_code": cert.certificate_code,
        },
        request=request,
    )

    if payload.finalize_immediately:
        _finalize_certificate_artifacts(
            db,
            cert=cert,
            institution=institution,
            student=student,
            actor_user=actor_user,
            request=request,
        )

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate certificate prevented by database constraint.",
        ) from exc
    db.refresh(cert)
    return cert


def update_certificate_draft(
    db: Session,
    *,
    cert: Certificate,
    payload: CertificateDraftUpdate,
) -> Certificate:
    if cert.status != CertificateStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only DRAFT certificates can be edited directly. Use controlled replacement for finalized certificates.",
        )
    if payload.template_id and payload.template_id not in CERTIFICATE_TEMPLATES:
        raise HTTPException(status_code=400, detail=f"Unknown template_id '{payload.template_id}'.")

    for field in (
        "certificate_type",
        "certificate_title",
        "degree_or_course",
        "department",
        "graduation_year",
        "issue_date",
        "signatory_name",
        "signatory_designation",
        "achievement_details",
        "template_id",
        "orientation",
        "accent_color",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(cert, field, val.strip() if isinstance(val, str) else val)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Duplicate certificate detected.") from exc
    db.refresh(cert)
    return cert


def generate_final_certificate(
    db: Session,
    *,
    cert: Certificate,
    institution: Institution,
    actor_user: User,
    request: Request | None = None,
) -> Certificate:
    student = db.get(Student, cert.student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")

    _finalize_certificate_artifacts(
        db,
        cert=cert,
        institution=institution,
        student=student,
        actor_user=actor_user,
        request=request,
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate certificate prevented by database constraint.",
        ) from exc
    db.refresh(cert)
    return cert


def replace_finalized_certificate(
    db: Session,
    *,
    prev_cert: Certificate,
    institution: Institution,
    actor_user: User,
    payload: CertificateReplaceRequest,
    request: Request | None = None,
) -> Certificate:
    if prev_cert.status == CertificateStatus.DRAFT or prev_cert.is_superseded:
        raise HTTPException(
            status_code=400,
            detail="Only active finalized certificates can undergo controlled replacement.",
        )

    student = db.get(Student, prev_cert.student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")

    prev_cert.is_superseded = True
    db.flush()

    grad_year = payload.graduation_year or prev_cert.graduation_year
    new_code = generate_unique_certificate_code(db, institution.institution_code, grad_year)
    template_id = payload.template_id or prev_cert.template_id
    if template_id not in CERTIFICATE_TEMPLATES:
        raise HTTPException(status_code=400, detail=f"Unknown template_id '{template_id}'.")

    new_cert = Certificate(
        certificate_code=new_code,
        institution_id=institution.id,
        student_id=student.id,
        issued_by_user_id=actor_user.id,
        certificate_type=prev_cert.certificate_type,
        credential_origin=prev_cert.credential_origin,
        certificate_title=(payload.certificate_title or prev_cert.certificate_title or "").strip() or None,
        degree_or_course=(payload.degree_or_course or prev_cert.degree_or_course).strip(),
        department=(payload.department or prev_cert.department).strip(),
        graduation_year=grad_year,
        issue_date=payload.issue_date or prev_cert.issue_date,
        signatory_name=(payload.signatory_name or prev_cert.signatory_name or "Authorized Signatory").strip(),
        signatory_designation=(payload.signatory_designation or prev_cert.signatory_designation or "Registrar").strip(),
        achievement_details=(
            payload.achievement_details.strip()
            if payload.achievement_details is not None
            else prev_cert.achievement_details
        ),
        template_id=template_id,
        template_version=CERTIFICATE_TEMPLATES[template_id].version,
        orientation=payload.orientation or prev_cert.orientation,
        accent_color=payload.accent_color or prev_cert.accent_color,
        document_hash_sha256=hashlib.sha256(f"DRAFT:{uuid.uuid4()}:{new_code}".encode("utf-8")).hexdigest(),
        pdf_storage_path="",
        qr_storage_path="",
        verification_url=build_verification_url(new_code),
        status=CertificateStatus.DRAFT,
        version=prev_cert.version + 1,
        is_superseded=False,
        replaced_certificate_id=prev_cert.id,
        replacement_status=(
            "PENDING_ORIGINAL_REVOCATION" if prev_cert.on_chain_anchored else "PENDING_REPLACEMENT_REGISTRATION"
        ),
        on_chain_anchored=False,
    )
    db.add(new_cert)
    db.flush()

    _finalize_certificate_artifacts(
        db,
        cert=new_cert,
        institution=institution,
        student=student,
        actor_user=actor_user,
        request=request,
    )

    record_audit_log(
        db,
        action="CERTIFICATE_REPLACED",
        entity_type="certificate",
        entity_id=new_cert.id,
        actor_user_id=actor_user.id,
        actor_role=actor_user.role.value,
        metadata={
            "replaced_certificate_id": str(prev_cert.id),
            "replaced_code": prev_cert.certificate_code,
            "new_code": new_cert.certificate_code,
            "reason": payload.replacement_reason.strip(),
        },
        request=request,
    )

    if student.user_id:
        create_notification(
            db,
            user_id=student.user_id,
            institution_id=institution.id,
            notification_type=NotificationType.CERTIFICATE_REPLACED,
            title="Certificate Replacement Issued",
            message=f"Certificate {prev_cert.certificate_code} was replaced with updated version {new_cert.certificate_code}.",
        )

    db.commit()
    db.refresh(new_cert)
    return new_cert


def to_certificate_detail(cert: Certificate, student: Student | None, institution: Institution | None) -> CertificateDetailRead:
    return CertificateDetailRead(
        id=cert.id,
        certificate_code=cert.certificate_code,
        institution_id=cert.institution_id,
        student_id=cert.student_id,
        student_name=student.full_name if student else None,
        student_registration_number=student.registration_number if student else None,
        institution_name=institution.name if institution else None,
        certificate_type=cert.certificate_type,
        credential_origin=cert.credential_origin,
        certificate_title=cert.certificate_title,
        degree_or_course=cert.degree_or_course,
        department=cert.department,
        graduation_year=cert.graduation_year,
        issue_date=cert.issue_date,
        signatory_name=cert.signatory_name,
        signatory_designation=cert.signatory_designation,
        achievement_details=cert.achievement_details,
        template_id=cert.template_id,
        template_version=cert.template_version,
        orientation=cert.orientation,
        accent_color=cert.accent_color,
        document_hash_sha256=cert.document_hash_sha256,
        file_size_bytes=cert.file_size_bytes,
        verification_url=cert.verification_url,
        generated_at=cert.generated_at,
        version=cert.version,
        is_superseded=cert.is_superseded,
        replaced_certificate_id=cert.replaced_certificate_id,
        replacement_status=cert.replacement_status,
        batch_id=cert.batch_id,
        status=cert.status,
        on_chain_anchored=cert.on_chain_anchored,
        on_chain_certificate_id=cert.on_chain_certificate_id,
        blockchain_tx_hash=cert.blockchain_tx_hash,
        blockchain_block_number=cert.blockchain_block_number,
        issuer_wallet_address=cert.issuer_wallet_address,
        blockchain_registered_at=cert.blockchain_registered_at,
        blockchain_network=cert.blockchain_network,
        blockchain_chain_id=cert.blockchain_chain_id,
        blockchain_contract_address=cert.blockchain_contract_address,
        revoked_at=cert.revoked_at,
        revocation_reason_code=cert.revocation_reason_code,
        revocation_tx_hash=cert.revocation_tx_hash,
        reconciliation_required=cert.reconciliation_required,
        download_count=cert.download_count,
        created_at=cert.created_at,
        updated_at=cert.updated_at,
    )


def get_certificate_version_chain(db: Session, cert: Certificate) -> list[Certificate]:
    """Walk backwards to root version, then forwards through all replacement versions."""
    root = cert
    seen = {root.id}
    while root.replaced_certificate_id and root.replaced_certificate_id not in seen:
        parent = db.get(Certificate, root.replaced_certificate_id)
        if not parent:
            break
        seen.add(parent.id)
        root = parent

    chain = [root]
    cur = root
    visited = {root.id}
    while True:
        nxt = db.scalar(select(Certificate).where(Certificate.replaced_certificate_id == cur.id))
        if not nxt or nxt.id in visited:
            break
        visited.add(nxt.id)
        chain.append(nxt)
        cur = nxt
    return chain

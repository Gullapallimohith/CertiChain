from datetime import date, datetime, timezone
import hashlib
from pathlib import Path
import secrets
import uuid
from fastapi import HTTPException, Request, UploadFile, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.certificate import Certificate
from app.models.enums import (
    CertificateStatus,
    CertificateType,
    CredentialOrigin,
    InstitutionStatus,
    NotificationType,
    StudentAcademicStatus,
    StudentLinkStatus,
    VerificationRequestStatus,
)
from app.models.institution import Institution, InstitutionRepresentative
from app.models.student import Student
from app.models.user import User
from app.models.verification_request import (
    CertificateVerificationRequest,
    LegacyVerificationAuditLog,
    LegacyVerificationDocument,
    LegacyVerificationReportVersion,
)
from app.schemas.legacy import (
    LegacyInstitutionComparisonRead,
    LegacyRequestDetailRead,
)
from app.services.audit_service import record_audit_log
from app.services.certificate_service import CERT_TYPE_LABELS, build_verification_url
from app.services.legacy_report_service import render_legacy_verification_report_pdf
from app.services.malware_service import scan_and_enforce_upload
from app.services.notification_service import create_notification
from app.services.qr_service import generate_qr_png_bytes
from app.services.storage_service import (
    ALLOWED_DOCUMENT_SPECS,
    _read_and_validate_upload,
    resolve_stored_document_path,
    write_private_bytes,
)

ALLOWED_LEGACY_TRANSITIONS: dict[VerificationRequestStatus, set[VerificationRequestStatus]] = {
    VerificationRequestStatus.SUBMITTED: {
        VerificationRequestStatus.UNDER_REVIEW,
        VerificationRequestStatus.ADDITIONAL_INFORMATION_REQUIRED,
        VerificationRequestStatus.INSTITUTION_VERIFIED,
        VerificationRequestStatus.REJECTED,
    },
    VerificationRequestStatus.UNDER_REVIEW: {
        VerificationRequestStatus.ADDITIONAL_INFORMATION_REQUIRED,
        VerificationRequestStatus.INSTITUTION_VERIFIED,
        VerificationRequestStatus.REJECTED,
    },
    VerificationRequestStatus.ADDITIONAL_INFORMATION_REQUIRED: {
        VerificationRequestStatus.UNDER_REVIEW,
        VerificationRequestStatus.INSTITUTION_VERIFIED,
        VerificationRequestStatus.REJECTED,
    },
    VerificationRequestStatus.INSTITUTION_VERIFIED: {
        VerificationRequestStatus.BLOCKCHAIN_PENDING,
        VerificationRequestStatus.BLOCKCHAIN_REGISTERED,
        VerificationRequestStatus.REVOKED,
    },
    VerificationRequestStatus.BLOCKCHAIN_PENDING: {
        VerificationRequestStatus.BLOCKCHAIN_REGISTERED,
        VerificationRequestStatus.INSTITUTION_VERIFIED,
        VerificationRequestStatus.REVOKED,
    },
    VerificationRequestStatus.BLOCKCHAIN_REGISTERED: {
        VerificationRequestStatus.REVOKED,
    },
    VerificationRequestStatus.REJECTED: set(),
    VerificationRequestStatus.REVOKED: set(),
}


def generate_legacy_request_code(db: Session, institution_code: str, year: int) -> str:
    clean_inst = "".join(ch for ch in institution_code.upper() if ch.isalnum())[:8] or "INST"
    for _ in range(10):
        candidate = f"LEG-{year}-{clean_inst}-{secrets.token_hex(4).upper()}"
        existing_req = db.scalar(
            select(CertificateVerificationRequest.id).where(CertificateVerificationRequest.request_code == candidate)
        )
        existing_cert = db.scalar(select(Certificate.id).where(Certificate.certificate_code == candidate))
        if not existing_req and not existing_cert:
            return candidate
    raise HTTPException(status_code=500, detail="Could not generate unique legacy request identifier.")


def _record_legacy_audit(
    db: Session,
    *,
    req: CertificateVerificationRequest,
    actor_user: User | None,
    action: str,
    previous_status: str | None,
    new_status: str,
    remarks: str | None = None,
) -> LegacyVerificationAuditLog:
    entry = LegacyVerificationAuditLog(
        verification_request_id=req.id,
        actor_user_id=actor_user.id if actor_user else None,
        actor_name=actor_user.full_name if actor_user else "System",
        actor_role=actor_user.role.value if actor_user else "SYSTEM",
        action=action,
        previous_status=previous_status,
        new_status=new_status,
        remarks=remarks,
    )
    db.add(entry)
    return entry


def _assert_transition(current: VerificationRequestStatus, target: VerificationRequestStatus) -> None:
    allowed = ALLOWED_LEGACY_TRANSITIONS.get(current, set())
    if target not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid legacy status transition from {current.value} to {target.value}.",
        )


def _assert_approved_active_institution(db: Session, institution: Institution, actor_user: User) -> None:
    if institution.status != InstitutionStatus.APPROVED or not institution.can_issue_certificates:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only APPROVED institutions with active privileges can verify or register legacy certificates.",
        )
    rep = db.scalar(
        select(InstitutionRepresentative).where(
            InstitutionRepresentative.institution_id == institution.id,
            InstitutionRepresentative.user_id == actor_user.id,
        )
    )
    if rep and not rep.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Deactivated institution representatives cannot process legacy verification requests.",
        )


def build_legacy_comparison(db: Session, req: CertificateVerificationRequest) -> LegacyInstitutionComparisonRead:
    stu = db.scalar(
        select(Student).where(
            Student.institution_id == req.target_institution_id,
            func.lower(Student.registration_number) == req.claimed_registration_number.strip().lower(),
        )
    )
    if not stu:
        return LegacyInstitutionComparisonRead(student_record_found=False)

    return LegacyInstitutionComparisonRead(
        student_record_found=True,
        matched_student_id=stu.id,
        matched_full_name=stu.full_name,
        matched_program=stu.program,
        matched_department=stu.department,
        matched_graduation_year=stu.graduation_year,
        name_matches=stu.full_name.strip().lower() == req.claimed_student_name.strip().lower(),
        graduation_year_matches=(
            stu.graduation_year == req.claimed_graduation_year if stu.graduation_year is not None else None
        ),
    )


def to_legacy_detail(
    db: Session,
    req: CertificateVerificationRequest,
    *,
    include_comparison: bool = False,
) -> LegacyRequestDetailRead:
    inst = db.get(Institution, req.target_institution_id)
    comp = build_legacy_comparison(db, req) if include_comparison else None
    return LegacyRequestDetailRead(
        id=req.id,
        request_code=req.request_code,
        student_user_id=req.student_user_id,
        target_institution_id=req.target_institution_id,
        target_institution_name=inst.name if inst else req.claimed_institution_name,
        claimed_registration_number=req.claimed_registration_number,
        claimed_student_name=req.claimed_student_name,
        claimed_institution_name=req.claimed_institution_name or (inst.name if inst else ""),
        claimed_degree_or_course=req.claimed_degree_or_course,
        claimed_department=req.claimed_department,
        claimed_graduation_year=req.claimed_graduation_year,
        claimed_issue_date=req.claimed_issue_date,
        original_certificate_number=req.original_certificate_number,
        certificate_type=req.certificate_type,
        uploaded_pdf_filename=req.uploaded_pdf_filename,
        uploaded_pdf_size_bytes=req.uploaded_pdf_size_bytes,
        uploaded_pdf_hash_sha256=req.uploaded_pdf_hash_sha256,
        status=req.status,
        reviewed_by_user_id=req.reviewed_by_user_id,
        reviewed_at=req.reviewed_at,
        decision_notes=req.decision_notes,
        rejection_reason=req.rejection_reason,
        additional_info_request_note=req.additional_info_request_note,
        resulting_certificate_id=req.resulting_certificate_id,
        has_verification_report=bool(req.verification_report_path),
        qr_available=bool(req.qr_storage_path),
        verification_url=req.verification_url,
        blockchain_tx_hash=req.blockchain_tx_hash,
        blockchain_block_number=req.blockchain_block_number,
        blockchain_registered_at=req.blockchain_registered_at,
        suspicious_flag=req.suspicious_flag,
        suspicious_reason=req.suspicious_reason,
        documents=req.documents,
        audit_logs=req.audit_logs,
        report_versions=req.report_versions,
        institutional_comparison=comp,
        created_at=req.created_at,
        updated_at=req.updated_at,
    )


async def submit_legacy_verification_request(
    db: Session,
    *,
    student_user: User,
    target_institution_id: uuid.UUID,
    claimed_student_name: str,
    claimed_registration_number: str,
    claimed_institution_name: str,
    certificate_type: CertificateType,
    claimed_degree_or_course: str,
    claimed_department: str,
    claimed_graduation_year: int,
    original_certificate_number: str,
    claimed_issue_date: date | None,
    certificate_pdf: UploadFile,
    supporting_files: list[UploadFile] | None = None,
    request: Request | None = None,
) -> CertificateVerificationRequest:
    institution = db.get(Institution, target_institution_id)
    if not institution or institution.status != InstitutionStatus.APPROVED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Target institution must be an approved CertiChain member institution.",
        )

    # Strictly validate main legacy certificate PDF (.pdf, MIME, %PDF- magic bytes, max size)
    pdf_only_spec = {".pdf": ALLOWED_DOCUMENT_SPECS[".pdf"]}
    orig_name, _ext, mime_type, pdf_bytes = await _read_and_validate_upload(certificate_pdf, pdf_only_spec)
    scan_and_enforce_upload(
        content=pdf_bytes,
        original_filename=orig_name,
        mime_type=mime_type,
        entity_type="legacy_certificate",
        db=db,
        institution_id=institution.id,
        uploaded_by_user_id=student_user.id,
    )
    pdf_sha256 = hashlib.sha256(pdf_bytes).hexdigest().lower()

    clean_orig_num = original_certificate_number.strip()
    if len(clean_orig_num) < 2:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Original certificate number is required.")

    # Prevent duplicate active submissions for same institution (PDF hash or certificate number)
    dup_active = db.scalar(
        select(CertificateVerificationRequest).where(
            CertificateVerificationRequest.target_institution_id == institution.id,
            CertificateVerificationRequest.status.notin_(
                [VerificationRequestStatus.REJECTED, VerificationRequestStatus.REVOKED]
            ),
            or_(
                CertificateVerificationRequest.uploaded_pdf_hash_sha256 == pdf_sha256,
                func.lower(CertificateVerificationRequest.original_certificate_number) == clean_orig_num.lower(),
            ),
        )
    )
    if dup_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Duplicate legacy submission rejected: an active request ({dup_active.request_code}) "
                "already exists for this certificate number or PDF SHA-256 hash."
            ),
        )

    # Check if this exact PDF hash already exists in certificates or other requests (suspicious monitoring flag)
    suspicious_flag = False
    suspicious_reason = None
    existing_global_cert = db.scalar(
        select(Certificate).where(Certificate.document_hash_sha256 == pdf_sha256)
    )
    existing_other_req = db.scalar(
        select(CertificateVerificationRequest).where(
            CertificateVerificationRequest.uploaded_pdf_hash_sha256 == pdf_sha256,
        )
    )
    if existing_global_cert:
        suspicious_flag = True
        suspicious_reason = f"Uploaded PDF hash already matches existing certificate {existing_global_cert.certificate_code}."
    elif existing_other_req:
        suspicious_flag = True
        suspicious_reason = f"Uploaded PDF hash matches prior legacy submission {existing_other_req.request_code}."

    request_code = generate_legacy_request_code(db, institution.institution_code, claimed_graduation_year)

    # Store original PDF completely unmodified under private storage
    orig_rel = Path("legacy") / str(institution.id) / request_code / f"original_{secrets.token_hex(4)}.pdf"
    write_private_bytes(relative_path=orig_rel, content=pdf_bytes, overwrite=False)

    req = CertificateVerificationRequest(
        request_code=request_code,
        student_user_id=student_user.id,
        target_institution_id=institution.id,
        claimed_registration_number=claimed_registration_number.strip(),
        claimed_student_name=claimed_student_name.strip(),
        claimed_institution_name=(claimed_institution_name or institution.name).strip(),
        claimed_degree_or_course=claimed_degree_or_course.strip(),
        claimed_department=claimed_department.strip(),
        claimed_graduation_year=claimed_graduation_year,
        claimed_issue_date=claimed_issue_date,
        original_certificate_number=clean_orig_num,
        certificate_type=certificate_type,
        uploaded_pdf_path=orig_rel.as_posix(),
        uploaded_pdf_filename=orig_name,
        uploaded_pdf_size_bytes=len(pdf_bytes),
        uploaded_pdf_hash_sha256=pdf_sha256,
        status=VerificationRequestStatus.SUBMITTED,
        suspicious_flag=suspicious_flag,
        suspicious_reason=suspicious_reason,
    )
    db.add(req)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate legacy verification request detected.",
        )

    # Store original PDF document record
    db.add(
        LegacyVerificationDocument(
            verification_request_id=req.id,
            uploaded_by_user_id=student_user.id,
            document_category="ORIGINAL_CERTIFICATE",
            original_filename=orig_name,
            storage_path=orig_rel.as_posix(),
            mime_type=mime_type,
            file_size_bytes=len(pdf_bytes),
            file_hash_sha256=pdf_sha256,
            notes="Original pre-CertiChain certificate PDF preserved unmodified.",
        )
    )

    # Save optional supporting documents
    for sup in supporting_files or []:
        if not sup or not sup.filename:
            continue
        s_name, s_ext, s_mime, s_bytes = await _read_and_validate_upload(sup, ALLOWED_DOCUMENT_SPECS)
        scan_and_enforce_upload(
            content=s_bytes,
            original_filename=s_name,
            mime_type=s_mime,
            entity_type="legacy_supporting",
            db=db,
            institution_id=institution.id,
            uploaded_by_user_id=student_user.id,
        )
        s_sha = hashlib.sha256(s_bytes).hexdigest().lower()
        s_rel = Path("legacy") / str(institution.id) / request_code / f"support_{uuid.uuid4().hex[:8]}{s_ext}"
        write_private_bytes(relative_path=s_rel, content=s_bytes, overwrite=False)
        db.add(
            LegacyVerificationDocument(
                verification_request_id=req.id,
                uploaded_by_user_id=student_user.id,
                document_category="SUPPORTING_DOCUMENT",
                original_filename=s_name,
                storage_path=s_rel.as_posix(),
                mime_type=s_mime,
                file_size_bytes=len(s_bytes),
                file_hash_sha256=s_sha,
            )
        )

    _record_legacy_audit(
        db,
        req=req,
        actor_user=student_user,
        action="LEGACY_REQUEST_SUBMITTED",
        previous_status=None,
        new_status=VerificationRequestStatus.SUBMITTED.value,
        remarks="Submitted original pre-CertiChain certificate PDF for institutional validation.",
    )
    record_audit_log(
        db,
        action="LEGACY_VERIFICATION_REQUEST_SUBMITTED",
        entity_type="legacy_verification_request",
        entity_id=req.id,
        actor_user_id=student_user.id,
        actor_role=student_user.role.value,
        metadata={"request_code": request_code, "target_institution_id": str(institution.id)},
        request=request,
    )
    create_notification(
        db,
        user_id=institution.owner_user_id,
        institution_id=institution.id,
        notification_type=NotificationType.LEGACY_REQUEST_SUBMITTED,
        title="New Legacy Verification Request",
        message=f"Request {request_code} submitted for {claimed_degree_or_course} ({claimed_graduation_year}).",
    )

    db.commit()
    db.refresh(req)
    return req


async def submit_additional_legacy_info(
    db: Session,
    *,
    req: CertificateVerificationRequest,
    student_user: User,
    note: str | None,
    supporting_files: list[UploadFile] | None = None,
    request: Request | None = None,
) -> CertificateVerificationRequest:
    if req.student_user_id != student_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied for this request.")
    _assert_transition(req.status, VerificationRequestStatus.UNDER_REVIEW)
    if req.status != VerificationRequestStatus.ADDITIONAL_INFORMATION_REQUIRED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Additional information can only be submitted when status is ADDITIONAL_INFORMATION_REQUIRED.",
        )

    files_saved = 0
    for sup in supporting_files or []:
        if not sup or not sup.filename:
            continue
        s_name, s_ext, s_mime, s_bytes = await _read_and_validate_upload(sup, ALLOWED_DOCUMENT_SPECS)
        scan_and_enforce_upload(
            content=s_bytes,
            original_filename=s_name,
            mime_type=s_mime,
            entity_type="legacy_additional_info",
            db=db,
            institution_id=req.target_institution_id,
            uploaded_by_user_id=student_user.id,
        )
        s_sha = hashlib.sha256(s_bytes).hexdigest().lower()
        s_rel = (
            Path("legacy")
            / str(req.target_institution_id)
            / req.request_code
            / f"addinfo_{uuid.uuid4().hex[:8]}{s_ext}"
        )
        write_private_bytes(relative_path=s_rel, content=s_bytes, overwrite=False)
        db.add(
            LegacyVerificationDocument(
                verification_request_id=req.id,
                uploaded_by_user_id=student_user.id,
                document_category="ADDITIONAL_INFO_DOCUMENT",
                original_filename=s_name,
                storage_path=s_rel.as_posix(),
                mime_type=s_mime,
                file_size_bytes=len(s_bytes),
                file_hash_sha256=s_sha,
                notes=note.strip() if note else None,
            )
        )
        files_saved += 1

    if files_saved == 0 and (not note or len(note.strip()) < 5):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either additional supporting documents or an explanatory response (at least 5 characters).",
        )

    prev = req.status.value
    req.status = VerificationRequestStatus.UNDER_REVIEW
    _record_legacy_audit(
        db,
        req=req,
        actor_user=student_user,
        action="LEGACY_ADDITIONAL_INFO_SUBMITTED",
        previous_status=prev,
        new_status=req.status.value,
        remarks=note.strip() if note else f"Uploaded {files_saved} additional supporting document(s).",
    )
    inst = db.get(Institution, req.target_institution_id)
    if inst:
        create_notification(
            db,
            user_id=inst.owner_user_id,
            institution_id=inst.id,
            notification_type=NotificationType.LEGACY_ADDITIONAL_INFO_SUBMITTED,
            title="Legacy Additional Information Provided",
            message=f"Student uploaded requested details for legacy verification request {req.request_code}.",
        )
    record_audit_log(
        db,
        action="LEGACY_ADDITIONAL_INFO_SUBMITTED",
        entity_type="legacy_verification_request",
        entity_id=req.id,
        actor_user_id=student_user.id,
        actor_role=student_user.role.value,
        metadata={"request_code": req.request_code, "files_saved": files_saved},
        request=request,
    )
    db.commit()
    db.refresh(req)
    return req


def transition_legacy_review(
    db: Session,
    *,
    request_id: uuid.UUID,
    institution: Institution,
    actor_user: User,
    target_status: VerificationRequestStatus,
    remarks: str | None = None,
    request: Request | None = None,
) -> CertificateVerificationRequest:
    req = db.scalar(
        select(CertificateVerificationRequest)
        .where(CertificateVerificationRequest.id == request_id)
        .with_for_update()
    )
    if not req or req.target_institution_id != institution.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Legacy verification request not found for this institution.",
        )

    _assert_approved_active_institution(db, institution, actor_user)
    _assert_transition(req.status, target_status)

    prev = req.status.value
    now = datetime.now(timezone.utc)
    clean_remarks = remarks.strip() if remarks else None

    if target_status in (
        VerificationRequestStatus.REJECTED,
        VerificationRequestStatus.ADDITIONAL_INFORMATION_REQUIRED,
    ):
        if not clean_remarks or len(clean_remarks) < 5:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Detailed remarks (minimum 5 characters) are required for this decision.",
            )

    req.status = target_status
    req.reviewed_by_user_id = actor_user.id
    req.reviewed_at = now
    if clean_remarks:
        req.decision_notes = clean_remarks

    if target_status == VerificationRequestStatus.UNDER_REVIEW:
        action_name = "LEGACY_MARKED_UNDER_REVIEW"
    elif target_status == VerificationRequestStatus.ADDITIONAL_INFORMATION_REQUIRED:
        action_name = "LEGACY_ADDITIONAL_INFO_REQUESTED"
        req.additional_info_request_note = clean_remarks
        create_notification(
            db,
            user_id=req.student_user_id,
            institution_id=institution.id,
            notification_type=NotificationType.LEGACY_ADDITIONAL_INFO_REQUIRED,
            title="Additional Information Requested (Legacy Certificate)",
            message=f"{institution.name} requested clarification for {req.request_code}: {clean_remarks}",
        )
    elif target_status == VerificationRequestStatus.REJECTED:
        action_name = "LEGACY_REQUEST_REJECTED"
        req.rejection_reason = clean_remarks
        create_notification(
            db,
            user_id=req.student_user_id,
            institution_id=institution.id,
            notification_type=NotificationType.LEGACY_REQUEST_REJECTED,
            title="Legacy Certificate Request Rejected",
            message=f"{institution.name} rejected {req.request_code}: {clean_remarks}",
        )
    elif target_status == VerificationRequestStatus.INSTITUTION_VERIFIED:
        action_name = "LEGACY_REQUEST_INSTITUTION_VERIFIED"
        _finalize_institution_verified_legacy(db, req=req, institution=institution, actor_user=actor_user, now=now)
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported review transition.")

    _record_legacy_audit(
        db,
        req=req,
        actor_user=actor_user,
        action=action_name,
        previous_status=prev,
        new_status=target_status.value,
        remarks=clean_remarks or f"Transitioned to {target_status.value}",
    )
    record_audit_log(
        db,
        action=action_name,
        entity_type="legacy_verification_request",
        entity_id=req.id,
        actor_user_id=actor_user.id,
        actor_role=actor_user.role.value,
        metadata={"request_code": req.request_code, "previous_status": prev, "new_status": target_status.value},
        request=request,
    )
    db.commit()
    db.refresh(req)
    return req


def _finalize_institution_verified_legacy(
    db: Session,
    *,
    req: CertificateVerificationRequest,
    institution: Institution,
    actor_user: User,
    now: datetime,
) -> Certificate:
    if req.resulting_certificate_id:
        existing_cert = db.get(Certificate, req.resulting_certificate_id)
        if existing_cert:
            return existing_cert

    # Prevent duplicate finalized hash registration across Certificates table
    dup_cert = db.scalar(select(Certificate).where(Certificate.document_hash_sha256 == req.uploaded_pdf_hash_sha256))
    if dup_cert:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot approve: this PDF SHA-256 hash is already registered to certificate {dup_cert.certificate_code}."
            ),
        )

    # Locate or create verified Student row linked to submitting student_user_id
    student = db.scalar(
        select(Student).where(
            Student.institution_id == institution.id,
            func.lower(Student.registration_number) == req.claimed_registration_number.strip().lower(),
        )
    )
    submitter = db.get(User, req.student_user_id)
    if not student:
        student = Student(
            institution_id=institution.id,
            user_id=req.student_user_id,
            registration_number=req.claimed_registration_number.strip(),
            full_name=req.claimed_student_name.strip(),
            email=submitter.email if submitter else f"legacy_{req.request_code.lower()}@example.invalid",
            department=req.claimed_department,
            program=req.claimed_degree_or_course,
            graduation_year=req.claimed_graduation_year,
            academic_status=StudentAcademicStatus.ALUMNI,
            link_status=StudentLinkStatus.VERIFIED,
            link_verified_at=now,
        )
        db.add(student)
        db.flush()
    elif student.user_id is None:
        student.user_id = req.student_user_id
        student.link_status = StudentLinkStatus.VERIFIED
        student.link_verified_at = now

    verification_url = build_verification_url(req.request_code)
    qr_bytes = generate_qr_png_bytes(verification_url)
    qr_rel = Path("certificates") / str(institution.id) / f"{req.request_code}.png"
    write_private_bytes(relative_path=qr_rel, content=qr_bytes, overwrite=True)

    report_bytes = render_legacy_verification_report_pdf(
        request_code=req.request_code,
        original_certificate_number=req.original_certificate_number,
        student_name=req.claimed_student_name,
        registration_number=req.claimed_registration_number,
        institution_name=institution.name,
        degree_or_course=req.claimed_degree_or_course,
        department=req.claimed_department,
        graduation_year=req.claimed_graduation_year,
        certificate_type_label=CERT_TYPE_LABELS.get(req.certificate_type, req.certificate_type.value),
        original_pdf_sha256=req.uploaded_pdf_hash_sha256,
        verification_status="INSTITUTION_VERIFIED (Blockchain Registration Pending)",
        verified_at=now,
        verification_url=verification_url,
        qr_png_bytes=qr_bytes,
        decision_notes=req.decision_notes,
    )
    existing_ver_count = (
        db.scalar(
            select(func.count(LegacyVerificationReportVersion.id)).where(
                LegacyVerificationReportVersion.verification_request_id == req.id
            )
        )
        or 0
    )
    v_num = existing_ver_count + 1
    report_rel = Path("legacy") / str(institution.id) / req.request_code / f"verification_report_v{v_num}.pdf"
    write_private_bytes(relative_path=report_rel, content=report_bytes, overwrite=False)
    db.add(
        LegacyVerificationReportVersion(
            verification_request_id=req.id,
            version_number=v_num,
            storage_path=report_rel.as_posix(),
            report_hash_sha256=hashlib.sha256(report_bytes).hexdigest(),
            verification_status_snapshot="INSTITUTION_VERIFIED",
            blockchain_tx_hash=None,
        )
    )

    cert = Certificate(
        certificate_code=req.request_code,
        institution_id=institution.id,
        student_id=student.id,
        issued_by_user_id=actor_user.id,
        certificate_type=req.certificate_type,
        credential_origin=CredentialOrigin.LEGACY_INSTITUTION_VERIFIED,
        certificate_title=f"Verified Legacy {CERT_TYPE_LABELS.get(req.certificate_type, 'Certificate')}",
        degree_or_course=req.claimed_degree_or_course,
        department=req.claimed_department,
        graduation_year=req.claimed_graduation_year,
        issue_date=req.claimed_issue_date or date(req.claimed_graduation_year, 1, 1),
        document_hash_sha256=req.uploaded_pdf_hash_sha256,
        file_size_bytes=req.uploaded_pdf_size_bytes,
        pdf_storage_path=req.uploaded_pdf_path,
        qr_storage_path=qr_rel.as_posix(),
        verification_url=verification_url,
        generated_at=now,
        status=CertificateStatus.PENDING_BLOCKCHAIN_REGISTRATION,
    )
    db.add(cert)
    db.flush()

    req.resulting_certificate_id = cert.id
    req.verification_report_path = report_rel.as_posix()
    req.qr_storage_path = qr_rel.as_posix()
    req.verification_url = verification_url

    create_notification(
        db,
        user_id=req.student_user_id,
        institution_id=institution.id,
        notification_type=NotificationType.LEGACY_INSTITUTION_VERIFIED,
        title="Legacy Certificate Verified by Institution",
        message=(
            f"{institution.name} approved your legacy certificate request {req.request_code}. "
            "Your digital verification report is now available; blockchain registration can now proceed."
        ),
    )
    return cert


def regenerate_legacy_verification_report(
    db: Session,
    *,
    req: CertificateVerificationRequest,
    cert: Certificate,
) -> None:
    institution = db.get(Institution, req.target_institution_id)
    if not institution or not req.qr_storage_path or not req.verification_url:
        return
    qr_path = resolve_stored_document_path(req.qr_storage_path)
    qr_bytes = qr_path.read_bytes()

    report_bytes = render_legacy_verification_report_pdf(
        request_code=req.request_code,
        original_certificate_number=req.original_certificate_number,
        student_name=req.claimed_student_name,
        registration_number=req.claimed_registration_number,
        institution_name=institution.name,
        degree_or_course=req.claimed_degree_or_course,
        department=req.claimed_department,
        graduation_year=req.claimed_graduation_year,
        certificate_type_label=CERT_TYPE_LABELS.get(req.certificate_type, req.certificate_type.value),
        original_pdf_sha256=req.uploaded_pdf_hash_sha256,
        verification_status=req.status.value,
        verified_at=req.reviewed_at,
        verification_url=req.verification_url,
        qr_png_bytes=qr_bytes,
        blockchain_tx_hash=req.blockchain_tx_hash,
        blockchain_block_number=req.blockchain_block_number,
        blockchain_network=cert.blockchain_network,
        decision_notes=req.decision_notes,
    )
    existing_ver_count = (
        db.scalar(
            select(func.count(LegacyVerificationReportVersion.id)).where(
                LegacyVerificationReportVersion.verification_request_id == req.id
            )
        )
        or 0
    )
    v_num = existing_ver_count + 1
    report_rel = Path("legacy") / str(institution.id) / req.request_code / f"verification_report_v{v_num}.pdf"
    write_private_bytes(relative_path=report_rel, content=report_bytes, overwrite=False)
    db.add(
        LegacyVerificationReportVersion(
            verification_request_id=req.id,
            version_number=v_num,
            storage_path=report_rel.as_posix(),
            report_hash_sha256=hashlib.sha256(report_bytes).hexdigest(),
            verification_status_snapshot=req.status.value,
            blockchain_tx_hash=req.blockchain_tx_hash,
        )
    )
    req.verification_report_path = report_rel.as_posix()

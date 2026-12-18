import csv
from datetime import date, datetime, timedelta, timezone
import hashlib
import io
import json
from pathlib import Path
import secrets
import uuid
import zipfile
from fastapi import HTTPException, Request, UploadFile, status
from openpyxl import Workbook, load_workbook
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.malware_service import scan_and_enforce_upload
from app.models.batch import (
    BatchProcessingEvent,
    CertificateIssuanceBatch,
    CertificateIssuanceBatchItem,
)
from app.models.blockchain import BlockchainTransaction
from app.models.certificate import Certificate
from app.models.enums import (
    BatchItemStatus,
    BatchProcessingStatus,
    BlockchainTransactionStatus,
    BlockchainTransactionType,
    CertificateStatus,
    CertificateType,
    CredentialOrigin,
    InstitutionStatus,
    NotificationType,
    StudentAcademicStatus,
    StudentLinkStatus,
)
from app.models.institution import Institution, InstitutionRepresentative
from app.models.student import Student
from app.models.user import User
from app.schemas.batch import (
    BatchDetailRead,
    BatchEventRead,
    BatchItemRead,
    BatchSummaryRead,
    BulkBatchConfirmSpreadsheetRequest,
    BulkBatchCreateFromDirectoryRequest,
    BulkBlockchainCandidateRead,
    BulkBlockchainPrepareResponse,
    BulkSamplePreviewRequest,
    BulkSpreadsheetPreviewResponse,
    BulkSpreadsheetPreviewRow,
)
from app.services.audit_service import record_audit_log
from app.services.blockchain_tx_service import (
    prepare_certificate_registration,
    submit_certificate_tx,
)
from app.services.certificate_service import (
    CERT_TYPE_LABELS,
    _finalize_certificate_artifacts,
    build_verification_url,
    generate_unique_certificate_code,
)
from app.services.notification_service import create_notification
from app.services.pdf_certificate_service import CERTIFICATE_TEMPLATES, render_certificate_pdf_bytes
from app.services.qr_service import generate_qr_png_bytes
from app.services.storage_service import resolve_stored_document_path, write_private_bytes
from app.services.student_import_service import _has_formula_injection, sanitize_csv_cell

BULK_TEMPLATE_COLUMNS = [
    "registration_number",
    "full_name",
    "department",
    "program",
    "specialization",
    "certificate_type",
    "certificate_title",
    "graduation_year",
    "issue_date",
    "academic_achievement",
    "signatory_name",
    "signatory_designation",
]

BULK_HEADER_ALIASES = {
    "registration_number": {"registration_number", "student registration number", "reg_no", "reg no", "registration no"},
    "full_name": {"full_name", "student_full_name", "student full name", "student_name", "name"},
    "department": {"department", "dept"},
    "program": {"program", "degree", "course", "degree_or_program", "degree or program", "degree_or_course"},
    "specialization": {"specialization", "major", "stream"},
    "certificate_type": {"certificate_type", "certificate type", "type"},
    "certificate_title": {"certificate_title", "certificate title", "title"},
    "graduation_year": {"graduation_year", "graduation year", "passout_year", "passing_year"},
    "issue_date": {"issue_date", "issue date", "date_of_issue"},
    "academic_achievement": {"academic_achievement", "academic achievement", "achievement_details", "honors"},
    "signatory_name": {"signatory_name", "signatory name"},
    "signatory_designation": {"signatory_designation", "signatory designation"},
}


def _assert_approved_issuing_institution(db: Session, institution: Institution, actor_user: User) -> None:
    if institution.status != InstitutionStatus.APPROVED or not institution.can_issue_certificates:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Institution with status {institution.status.value} cannot perform bulk certificate issuance.",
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
            detail="Inactive representatives cannot issue bulk certificates.",
        )


def _generate_batch_code(db: Session, institution_code: str) -> str:
    clean_inst = "".join(ch for ch in institution_code.upper() if ch.isalnum())[:8] or "INST"
    year = datetime.now(timezone.utc).year
    for _ in range(10):
        candidate = f"BATCH-{year}-{clean_inst}-{secrets.token_hex(3).upper()}"
        exists = db.scalar(select(CertificateIssuanceBatch.id).where(CertificateIssuanceBatch.batch_code == candidate))
        if not exists:
            return candidate
    raise HTTPException(status_code=500, detail="Could not allocate unique batch identifier.")


def _record_batch_event(
    db: Session,
    *,
    batch: CertificateIssuanceBatch,
    event_type: str,
    message: str,
    actor_user_id: uuid.UUID | None = None,
    batch_item_id: uuid.UUID | None = None,
    metadata: dict | None = None,
) -> BatchProcessingEvent:
    ev = BatchProcessingEvent(
        batch_id=batch.id,
        batch_item_id=batch_item_id,
        actor_user_id=actor_user_id,
        event_type=event_type,
        message=message,
        metadata_json=metadata,
    )
    db.add(ev)
    return ev


def build_bulk_issuance_template_xlsx() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "BulkCertificates"
    ws.append(BULK_TEMPLATE_COLUMNS)
    ws.append(
        [
            "DEMO-2026-CS-001",
            "Aarav Kulkarni",
            "Computer Science and Engineering",
            "B.Tech Computer Science",
            "Distributed Systems",
            "DEGREE",
            "Bachelor of Technology in Computer Science",
            2026,
            "2026-06-15",
            "First Class with Distinction",
            "Dr. Rajesh Menon",
            "Controller of Examinations",
        ]
    )
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def build_bulk_issuance_template_csv() -> bytes:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(BULK_TEMPLATE_COLUMNS)
    writer.writerow(
        [
            "DEMO-2026-CS-001",
            "Aarav Kulkarni",
            "Computer Science and Engineering",
            "B.Tech Computer Science",
            "Distributed Systems",
            "DEGREE",
            "Bachelor of Technology in Computer Science",
            2026,
            "2026-06-15",
            "First Class with Distinction",
            "Dr. Rajesh Menon",
            "Controller of Examinations",
        ]
    )
    return out.getvalue().encode("utf-8")


def _parse_bulk_spreadsheet_rows(raw_bytes: bytes, ext: str) -> tuple[list[str], list[dict[str, object]]]:
    if ext == ".csv":
        try:
            text_data = raw_bytes.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=400, detail="CSV file must be UTF-8 encoded.") from exc
        reader = csv.DictReader(io.StringIO(text_data))
        if not reader.fieldnames:
            raise HTTPException(status_code=400, detail="CSV header row is missing.")
        headers = [h.strip() for h in reader.fieldnames if h is not None]
        rows = [{k.strip(): v for k, v in row.items() if k is not None} for row in reader]
        return headers, rows

    try:
        wb = load_workbook(io.BytesIO(raw_bytes), read_only=True, data_only=True)
        ws = wb.active
        iter_rows = ws.iter_rows(values_only=True)
        header_row = next(iter_rows, None)
        if not header_row:
            raise HTTPException(status_code=400, detail="Excel sheet is empty.")
        headers = [str(h).strip() if h is not None else f"col_{i}" for i, h in enumerate(header_row)]
        rows = []
        for raw_row in iter_rows:
            if raw_row is None or all(cell is None or str(cell).strip() == "" for cell in raw_row):
                continue
            item = {headers[i]: (raw_row[i] if i < len(raw_row) else None) for i in range(len(headers))}
            rows.append(item)
        return headers, rows
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Unable to parse spreadsheet. Upload a valid .xlsx or .csv file.") from exc


async def preview_bulk_issuance_spreadsheet(
    db: Session,
    *,
    institution: Institution,
    file: UploadFile,
    column_mapping_json: str | None = None,
) -> BulkSpreadsheetPreviewResponse:
    filename = (file.filename or "upload").strip()
    ext = Path(filename).suffix.lower()
    if ext not in (".xlsx", ".csv"):
        raise HTTPException(status_code=400, detail="Only .xlsx and .csv spreadsheets are supported for bulk issuance.")

    raw_bytes = await file.read()
    if not raw_bytes or len(raw_bytes) > settings.max_upload_size_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"Spreadsheet must be non-empty and under {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )

    scan_and_enforce_upload(
        content=raw_bytes,
        original_filename=filename,
        mime_type=file.content_type
        or ("text/csv" if ext == ".csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        entity_type="bulk_issuance_spreadsheet",
        db=db,
        institution_id=institution.id,
    )

    if ext == ".xlsx" and not raw_bytes.startswith(b"PK\x03\x04"):
        raise HTTPException(status_code=400, detail="Uploaded .xlsx file signature is invalid.")

    headers, raw_rows = _parse_bulk_spreadsheet_rows(raw_bytes, ext)
    if not raw_rows:
        raise HTTPException(status_code=400, detail="Spreadsheet contains no certificate rows.")
    if len(raw_rows) > settings.MAX_BATCH_ITEMS:
        raise HTTPException(
            status_code=400,
            detail=f"Bulk batch exceeds maximum limit of {settings.MAX_BATCH_ITEMS} rows per batch.",
        )

    custom_mapping: dict[str, str] = {}
    if column_mapping_json:
        try:
            parsed = json.loads(column_mapping_json)
            if isinstance(parsed, dict):
                custom_mapping = {str(k).strip(): str(v).strip() for k, v in parsed.items() if v}
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail="column_mapping must be valid JSON.") from exc

    resolved_map: dict[str, str] = {}
    for target, aliases in BULK_HEADER_ALIASES.items():
        if target in custom_mapping and custom_mapping[target] in headers:
            resolved_map[target] = custom_mapping[target]
            continue
        for hdr in headers:
            if hdr.lower().strip() in aliases:
                resolved_map[target] = hdr
                break

    existing_students = {
        s.registration_number.strip().lower(): s
        for s in db.scalars(select(Student).where(Student.institution_id == institution.id))
    }

    seen_keys: set[tuple[str, str, str, int]] = set()
    preview_rows: list[BulkSpreadsheetPreviewRow] = []
    valid_cnt = 0
    invalid_cnt = 0
    dup_cnt = 0
    unmatched_cnt = 0

    for idx, row in enumerate(raw_rows, start=1):
        def _val(field: str) -> str:
            col = resolved_map.get(field)
            v = row.get(col) if col else None
            if v is None:
                return ""
            if isinstance(v, datetime):
                return v.date().isoformat()
            if isinstance(v, date):
                return v.isoformat()
            return str(v).strip()

        reg_no = _val("registration_number")
        full_name = _val("full_name")
        dept = _val("department")
        program = _val("program")
        spec = _val("specialization") or None
        cert_type_raw = (_val("certificate_type") or "DEGREE").upper().replace(" ", "_")
        cert_title = _val("certificate_title") or None
        grad_yr_raw = _val("graduation_year")
        issue_date_raw = _val("issue_date")
        achievement = _val("academic_achievement") or None
        sig_name = _val("signatory_name") or None
        sig_desig = _val("signatory_designation") or None

        errors: list[str] = []
        for field_name, val in (
            ("registration_number", reg_no),
            ("full_name", full_name),
            ("department", dept),
            ("program", program),
            ("certificate_title", cert_title or ""),
            ("academic_achievement", achievement or ""),
            ("signatory_name", sig_name or ""),
        ):
            if _has_formula_injection(val):
                errors.append(f"Unsafe spreadsheet formula syntax detected in {field_name}.")

        if not reg_no:
            errors.append("registration_number is required.")
        if not full_name:
            errors.append("full_name is required.")
        if not dept:
            errors.append("department is required.")
        if not program:
            errors.append("program/degree_or_course is required.")

        valid_cert_type = None
        try:
            valid_cert_type = CertificateType(cert_type_raw)
        except ValueError:
            errors.append(f"Invalid certificate_type '{cert_type_raw}'.")

        grad_year: int | None = None
        try:
            grad_year = int(float(grad_yr_raw))
            if grad_year < 1950 or grad_year > 2100:
                errors.append("graduation_year must be between 1950 and 2100.")
        except (ValueError, TypeError):
            errors.append("graduation_year must be an integer year.")

        parsed_issue_date: str | None = None
        if not issue_date_raw:
            parsed_issue_date = date.today().isoformat()
        else:
            try:
                parsed_issue_date = date.fromisoformat(issue_date_raw[:10]).isoformat()
            except ValueError:
                errors.append(f"Invalid issue_date '{issue_date_raw}' (expected YYYY-MM-DD).")

        matched_stu = existing_students.get(reg_no.lower()) if reg_no else None
        is_duplicate = False
        if matched_stu and valid_cert_type and grad_year is not None:
            existing_cert = db.scalar(
                select(Certificate.id).where(
                    Certificate.institution_id == institution.id,
                    Certificate.student_id == matched_stu.id,
                    Certificate.certificate_type == valid_cert_type,
                    Certificate.degree_or_course == program,
                    Certificate.graduation_year == grad_year,
                    Certificate.is_superseded.is_(False),
                )
            )
            if existing_cert:
                is_duplicate = True
                errors.append("Active certificate already exists for this student, type, program, and graduation year.")

        if reg_no and valid_cert_type and grad_year is not None:
            dedup_key = (reg_no.lower(), valid_cert_type.value, program.lower(), grad_year)
            if dedup_key in seen_keys:
                is_duplicate = True
                errors.append("Duplicate student certificate row inside uploaded spreadsheet.")
            else:
                seen_keys.add(dedup_key)

        if errors:
            v_status = "DUPLICATE" if is_duplicate else "INVALID"
            invalid_cnt += 1
            if is_duplicate:
                dup_cnt += 1
        elif not matched_stu:
            v_status = "UNMATCHED_STUDENT"
            unmatched_cnt += 1
        else:
            v_status = "VALID"
            valid_cnt += 1

        preview_rows.append(
            BulkSpreadsheetPreviewRow(
                row_index=idx,
                registration_number=reg_no,
                student_full_name=full_name,
                department=dept,
                degree_or_course=program,
                specialization=spec,
                certificate_type=cert_type_raw,
                certificate_title=cert_title,
                graduation_year=grad_year,
                issue_date=parsed_issue_date,
                academic_achievement=achievement,
                signatory_name=sig_name,
                signatory_designation=sig_desig,
                matched_student_id=matched_stu.id if matched_stu else None,
                matched_student_email=matched_stu.email if matched_stu else None,
                validation_status=v_status,
                errors=errors,
            )
        )

    return BulkSpreadsheetPreviewResponse(
        filename=filename,
        file_format=ext.lstrip(".").upper(),
        detected_columns=headers,
        total_rows=len(preview_rows),
        valid_rows=valid_cnt,
        invalid_rows=invalid_cnt,
        duplicate_rows=dup_cnt,
        unmatched_student_rows=unmatched_cnt,
        rows=preview_rows,
    )


def render_bulk_sample_preview_pdf(
    *,
    institution: Institution,
    payload: BulkSamplePreviewRequest,
) -> bytes:
    if payload.config.template_id not in CERTIFICATE_TEMPLATES:
        raise HTTPException(status_code=400, detail=f"Unknown template_id '{payload.config.template_id}'.")

    sample_code = f"PREVIEW-{institution.institution_code[:6].upper()}-{payload.graduation_year}"
    qr_bytes = generate_qr_png_bytes(build_verification_url(sample_code))
    location = ", ".join(p for p in (institution.city, institution.state, institution.country) if p)

    def _opt_path(rel: str | None) -> Path | None:
        if not rel:
            return None
        try:
            return resolve_stored_document_path(rel)
        except HTTPException:
            return None

    return render_certificate_pdf_bytes(
        template_id=payload.config.template_id,
        orientation=payload.config.orientation,
        accent_color_hex=payload.config.accent_color,
        institution_name=institution.name,
        institution_location=location,
        certificate_title=payload.config.certificate_title,
        certificate_type_label=CERT_TYPE_LABELS.get(payload.config.certificate_type, payload.config.certificate_type.value),
        student_name=payload.student_name,
        registration_number=payload.registration_number,
        degree_or_course=payload.config.degree_or_course_override or payload.degree_or_course,
        department=payload.department,
        graduation_year=payload.graduation_year,
        issue_date_str=payload.config.issue_date.isoformat(),
        certificate_code=sample_code,
        signatory_name=payload.config.signatory_name,
        signatory_designation=payload.config.signatory_designation,
        achievement_details=payload.config.achievement_details,
        qr_png_bytes=qr_bytes,
        logo_path=_opt_path(institution.logo_storage_path),
        seal_path=_opt_path(institution.seal_storage_path),
        signature_path=_opt_path(institution.signature_storage_path),
        is_draft_watermark=True,
    )


def create_batch_from_directory(
    db: Session,
    *,
    institution: Institution,
    actor_user: User,
    payload: BulkBatchCreateFromDirectoryRequest,
    request: Request | None = None,
) -> CertificateIssuanceBatch:
    _assert_approved_issuing_institution(db, institution, actor_user)
    if payload.config.template_id not in CERTIFICATE_TEMPLATES:
        raise HTTPException(status_code=400, detail=f"Unknown template_id '{payload.config.template_id}'.")

    stmt = select(Student).where(
        Student.institution_id == institution.id,
        Student.academic_status != StudentAcademicStatus.ARCHIVED,
    )
    if payload.student_ids:
        stmt = stmt.where(Student.id.in_(payload.student_ids))
    if payload.department and payload.department.strip():
        stmt = stmt.where(Student.department.ilike(payload.department.strip()))
    if payload.program and payload.program.strip():
        stmt = stmt.where(Student.program.ilike(payload.program.strip()))
    if payload.graduation_year:
        stmt = stmt.where(Student.graduation_year == payload.graduation_year)
    if payload.academic_year and payload.academic_year.strip():
        stmt = stmt.where(Student.academic_year == payload.academic_year.strip())

    students = list(db.scalars(stmt.order_by(Student.registration_number.asc())))
    if not students:
        raise HTTPException(status_code=400, detail="No eligible students matched the selection filters.")
    if len(students) > settings.MAX_BATCH_ITEMS:
        raise HTTPException(
            status_code=400,
            detail=f"Selected {len(students)} students exceeds max batch size ({settings.MAX_BATCH_ITEMS}).",
        )

    batch_code = _generate_batch_code(db, institution.institution_code)
    tmpl = CERTIFICATE_TEMPLATES[payload.config.template_id]
    initial_status = BatchProcessingStatus.QUEUED if payload.queue_immediately else BatchProcessingStatus.READY

    batch = CertificateIssuanceBatch(
        batch_code=batch_code,
        institution_id=institution.id,
        created_by_user_id=actor_user.id,
        source_type="DIRECTORY",
        certificate_type=payload.config.certificate_type,
        template_id=payload.config.template_id,
        template_version=tmpl.version,
        orientation=payload.config.orientation,
        accent_color=payload.config.accent_color,
        shared_config_json=payload.config.model_dump(mode="json"),
        status=initial_status,
        total_records=len(students),
    )
    db.add(batch)
    db.flush()

    for idx, stu in enumerate(students, start=1):
        degree = payload.config.degree_or_course_override or stu.program
        grad_year = stu.graduation_year or payload.graduation_year or payload.config.issue_date.year
        db.add(
            CertificateIssuanceBatchItem(
                batch_id=batch.id,
                institution_id=institution.id,
                student_id=stu.id,
                row_index=idx,
                registration_number=stu.registration_number,
                student_full_name=stu.full_name,
                department=stu.department,
                degree_or_course=degree,
                specialization=stu.specialization,
                certificate_type=payload.config.certificate_type,
                certificate_title=payload.config.certificate_title,
                graduation_year=grad_year,
                issue_date=payload.config.issue_date,
                academic_achievement=payload.config.achievement_details or stu.honors_or_distinctions,
                signatory_name=payload.config.signatory_name,
                signatory_designation=payload.config.signatory_designation,
                validation_status="VALID",
                status=BatchItemStatus.PENDING,
            )
        )

    _record_batch_event(
        db,
        batch=batch,
        actor_user_id=actor_user.id,
        event_type="BATCH_CREATED",
        message=f"Created directory bulk batch {batch_code} with {len(students)} student(s).",
    )
    if payload.queue_immediately:
        _record_batch_event(
            db,
            batch=batch,
            actor_user_id=actor_user.id,
            event_type="BATCH_QUEUED",
            message="Batch queued for persistent background worker PDF generation.",
        )
        create_notification(
            db,
            user_id=institution.owner_user_id,
            institution_id=institution.id,
            notification_type=NotificationType.BULK_GENERATION_STARTED,
            title="Bulk Certificate Batch Started",
            message=f"Batch {batch_code} ({len(students)} certificates) has been queued for generation.",
        )

    record_audit_log(
        db,
        action="BULK_BATCH_CREATED",
        entity_type="certificate_issuance_batch",
        entity_id=batch.id,
        actor_user_id=actor_user.id,
        actor_role=actor_user.role.value,
        metadata={"batch_code": batch_code, "source_type": "DIRECTORY", "total_records": len(students)},
        request=request,
    )
    db.commit()
    db.refresh(batch)
    return batch


def create_batch_from_spreadsheet(
    db: Session,
    *,
    institution: Institution,
    actor_user: User,
    payload: BulkBatchConfirmSpreadsheetRequest,
    request: Request | None = None,
) -> CertificateIssuanceBatch:
    _assert_approved_issuing_institution(db, institution, actor_user)
    if payload.config.template_id not in CERTIFICATE_TEMPLATES:
        raise HTTPException(status_code=400, detail=f"Unknown template_id '{payload.config.template_id}'.")
    if len(payload.rows) > settings.MAX_BATCH_ITEMS:
        raise HTTPException(
            status_code=400,
            detail=f"Spreadsheet exceeds maximum batch size ({settings.MAX_BATCH_ITEMS}).",
        )

    for row in payload.rows:
        for val in (
            row.registration_number,
            row.student_full_name,
            row.department,
            row.degree_or_course,
            row.certificate_title or "",
            row.academic_achievement or "",
            row.signatory_name or "",
        ):
            if _has_formula_injection(val):
                raise HTTPException(
                    status_code=400,
                    detail=f"Row {row.row_index}: unsafe spreadsheet formula trigger rejected.",
                )

    existing_students = {
        s.registration_number.strip().lower(): s
        for s in db.scalars(select(Student).where(Student.institution_id == institution.id))
    }

    batch_code = _generate_batch_code(db, institution.institution_code)
    tmpl = CERTIFICATE_TEMPLATES[payload.config.template_id]
    initial_status = BatchProcessingStatus.QUEUED if payload.queue_immediately else BatchProcessingStatus.READY

    batch = CertificateIssuanceBatch(
        batch_code=batch_code,
        institution_id=institution.id,
        created_by_user_id=actor_user.id,
        source_type=payload.source_type,
        original_filename=payload.original_filename.strip()[:255],
        certificate_type=payload.config.certificate_type,
        template_id=payload.config.template_id,
        template_version=tmpl.version,
        orientation=payload.config.orientation,
        accent_color=payload.config.accent_color,
        shared_config_json=payload.config.model_dump(mode="json"),
        status=initial_status,
        total_records=len(payload.rows),
    )
    db.add(batch)
    db.flush()

    for row in payload.rows:
        reg_key = row.registration_number.strip().lower()
        student = existing_students.get(reg_key)
        if not student and payload.create_unmatched_students:
            provided_email = (
                payload.unmatched_student_emails.get(row.registration_number)
                or f"{''.join(ch for ch in reg_key if ch.isalnum())[:24]}.{secrets.token_hex(2)}@students.{institution.official_domain}"
            )
            student = Student(
                institution_id=institution.id,
                registration_number=row.registration_number.strip(),
                full_name=row.student_full_name.strip(),
                email=provided_email,
                department=row.department.strip(),
                program=row.degree_or_course.strip(),
                specialization=row.specialization.strip() if row.specialization else None,
                graduation_year=row.graduation_year,
                academic_status=StudentAcademicStatus.GRADUATED,
                link_status=StudentLinkStatus.UNLINKED,
            )
            db.add(student)
            db.flush()
            existing_students[reg_key] = student

        item_status = BatchItemStatus.PENDING
        v_status = "VALID" if student else "UNMATCHED_STUDENT"
        err_msg = None if student else "Unmatched student registration number; enable explicit student creation or add to directory."

        db.add(
            CertificateIssuanceBatchItem(
                batch_id=batch.id,
                institution_id=institution.id,
                student_id=student.id if student else None,
                row_index=row.row_index,
                registration_number=row.registration_number.strip(),
                student_full_name=row.student_full_name.strip(),
                department=row.department.strip(),
                degree_or_course=row.degree_or_course.strip(),
                specialization=row.specialization.strip() if row.specialization else None,
                certificate_type=row.certificate_type,
                certificate_title=(row.certificate_title or payload.config.certificate_title).strip(),
                graduation_year=row.graduation_year,
                issue_date=row.issue_date,
                academic_achievement=(row.academic_achievement or payload.config.achievement_details),
                signatory_name=(row.signatory_name or payload.config.signatory_name).strip(),
                signatory_designation=(row.signatory_designation or payload.config.signatory_designation).strip(),
                validation_status=v_status,
                status=item_status,
                error_message=err_msg,
            )
        )

    _record_batch_event(
        db,
        batch=batch,
        actor_user_id=actor_user.id,
        event_type="BATCH_CREATED",
        message=f"Created {payload.source_type} bulk batch {batch_code} ({len(payload.rows)} rows).",
    )
    if payload.queue_immediately:
        _record_batch_event(
            db,
            batch=batch,
            actor_user_id=actor_user.id,
            event_type="BATCH_QUEUED",
            message="Batch queued for persistent background worker PDF generation.",
        )
        create_notification(
            db,
            user_id=institution.owner_user_id,
            institution_id=institution.id,
            notification_type=NotificationType.BULK_GENERATION_STARTED,
            title="Bulk Certificate Batch Started",
            message=f"Batch {batch_code} ({len(payload.rows)} rows) has been queued for generation.",
        )

    record_audit_log(
        db,
        action="BULK_BATCH_CREATED",
        entity_type="certificate_issuance_batch",
        entity_id=batch.id,
        actor_user_id=actor_user.id,
        actor_role=actor_user.role.value,
        metadata={"batch_code": batch_code, "source_type": payload.source_type, "total_records": len(payload.rows)},
        request=request,
    )
    db.commit()
    db.refresh(batch)
    return batch


def _recompute_batch_counts(db: Session, batch: CertificateIssuanceBatch) -> None:
    items = list(db.scalars(select(CertificateIssuanceBatchItem).where(CertificateIssuanceBatchItem.batch_id == batch.id)))
    batch.total_records = len(items)
    batch.successful_records = sum(
        1
        for i in items
        if i.status
        in (
            BatchItemStatus.GENERATED,
            BatchItemStatus.BLOCKCHAIN_QUEUED,
            BatchItemStatus.BLOCKCHAIN_SUBMITTED,
            BatchItemStatus.BLOCKCHAIN_CONFIRMED,
        )
    )
    batch.failed_records = sum(1 for i in items if i.status == BatchItemStatus.FAILED)
    batch.skipped_records = sum(1 for i in items if i.status == BatchItemStatus.SKIPPED)
    batch.cancelled_records = sum(1 for i in items if i.status == BatchItemStatus.CANCELLED)


def recover_interrupted_batches(db: Session) -> int:
    """Called at backend startup to safely recover any batches left PROCESSING on abrupt restart."""
    stuck_batches = list(
        db.scalars(
            select(CertificateIssuanceBatch).where(
                CertificateIssuanceBatch.status == BatchProcessingStatus.PROCESSING
            )
        )
    )
    recovered = 0
    for b in stuck_batches:
        stuck_items = list(
            db.scalars(
                select(CertificateIssuanceBatchItem).where(
                    CertificateIssuanceBatchItem.batch_id == b.id,
                    CertificateIssuanceBatchItem.status == BatchItemStatus.GENERATING,
                )
            )
        )
        for item in stuck_items:
            if item.certificate_id:
                item.status = BatchItemStatus.GENERATED
            else:
                item.status = BatchItemStatus.PENDING
        b.status = BatchProcessingStatus.QUEUED
        _record_batch_event(
            db,
            batch=b,
            event_type="WORKER_RECOVERED",
            message="Recovered interrupted batch after backend restart; resuming unprocessed items.",
        )
        recovered += 1
    if recovered:
        db.commit()
    return recovered


def process_single_batch(db: Session, batch_id: uuid.UUID) -> CertificateIssuanceBatch | None:
    """
    Processes one QUEUED batch cleanly using PostgreSQL row locking (FOR UPDATE SKIP LOCKED),
    per-item savepoints, duplicate checks, and dynamic institution authorization re-checks.
    """
    batch = db.scalar(
        select(CertificateIssuanceBatch)
        .where(
            CertificateIssuanceBatch.id == batch_id,
            CertificateIssuanceBatch.status == BatchProcessingStatus.QUEUED,
        )
        .with_for_update(skip_locked=True)
    )
    if not batch:
        return None

    now = datetime.now(timezone.utc)
    if not batch.started_at:
        batch.started_at = now
    batch.status = BatchProcessingStatus.PROCESSING
    _record_batch_event(
        db,
        batch=batch,
        event_type="WORKER_CLAIMED",
        message=f"Worker claimed batch {batch.batch_code} for certificate generation.",
    )
    db.commit()

    actor_user = db.get(User, batch.created_by_user_id)
    pending_items = list(
        db.scalars(
            select(CertificateIssuanceBatchItem)
            .where(
                CertificateIssuanceBatchItem.batch_id == batch.id,
                CertificateIssuanceBatchItem.status == BatchItemStatus.PENDING,
            )
            .order_by(CertificateIssuanceBatchItem.row_index.asc())
        )
    )

    halted_by_suspension = False
    for item in pending_items:
        # Refresh batch & institution status before EVERY item!
        db.expire_all()
        cur_batch = db.get(CertificateIssuanceBatch, batch.id)
        if not cur_batch or cur_batch.status == BatchProcessingStatus.CANCELLED:
            break

        cur_inst = db.get(Institution, cur_batch.institution_id)
        if not cur_inst or cur_inst.status != InstitutionStatus.APPROVED or not cur_inst.can_issue_certificates:
            halted_by_suspension = True
            item_row = db.get(CertificateIssuanceBatchItem, item.id)
            if item_row and item_row.status == BatchItemStatus.PENDING:
                item_row.status = BatchItemStatus.SKIPPED
                item_row.error_message = (
                    f"Issuance halted: institution status is {cur_inst.status.value if cur_inst else 'UNKNOWN'}."
                )
            _record_batch_event(
                db,
                batch=cur_batch,
                batch_item_id=item.id,
                event_type="ITEM_SKIPPED_SUSPENDED",
                message=f"Row {item.row_index} skipped because institution is no longer authorized to issue.",
            )
            db.commit()
            continue

        item_row = db.get(CertificateIssuanceBatchItem, item.id)
        if not item_row or item_row.status != BatchItemStatus.PENDING:
            continue
        if item_row.certificate_id:
            item_row.status = BatchItemStatus.GENERATED
            db.commit()
            continue

        item_row.status = BatchItemStatus.GENERATING
        db.commit()

        try:
            with db.begin_nested():
                stu = db.get(Student, item_row.student_id) if item_row.student_id else None
                if not stu or stu.institution_id != cur_inst.id:
                    stu = db.scalar(
                        select(Student).where(
                            Student.institution_id == cur_inst.id,
                            func.lower(Student.registration_number) == item_row.registration_number.strip().lower(),
                        )
                    )
                if not stu:
                    raise ValueError(
                        f"Student registration number '{item_row.registration_number}' is not registered in directory."
                    )
                item_row.student_id = stu.id

                existing_dup = db.scalar(
                    select(Certificate.id).where(
                        Certificate.institution_id == cur_inst.id,
                        Certificate.student_id == stu.id,
                        Certificate.certificate_type == item_row.certificate_type,
                        Certificate.degree_or_course == item_row.degree_or_course,
                        Certificate.graduation_year == item_row.graduation_year,
                        Certificate.is_superseded.is_(False),
                    )
                )
                if existing_dup:
                    raise ValueError(
                        "Duplicate active certificate exists for this student, certificate type, program, and graduation year."
                    )

                cert_code = generate_unique_certificate_code(db, cur_inst.institution_code, item_row.graduation_year)
                placeholder_hash = hashlib.sha256(f"BATCH_DRAFT:{uuid.uuid4()}:{cert_code}".encode("utf-8")).hexdigest()
                cert = Certificate(
                    certificate_code=cert_code,
                    institution_id=cur_inst.id,
                    student_id=stu.id,
                    issued_by_user_id=actor_user.id if actor_user else cur_inst.owner_user_id,
                    batch_id=cur_batch.id,
                    certificate_type=item_row.certificate_type,
                    credential_origin=CredentialOrigin.BLOCKCHAIN_ISSUED,
                    certificate_title=item_row.certificate_title,
                    degree_or_course=item_row.degree_or_course,
                    department=item_row.department,
                    graduation_year=item_row.graduation_year,
                    issue_date=item_row.issue_date,
                    signatory_name=item_row.signatory_name or "Authorized Signatory",
                    signatory_designation=item_row.signatory_designation or "Registrar",
                    achievement_details=item_row.academic_achievement,
                    template_id=cur_batch.template_id,
                    template_version=cur_batch.template_version,
                    orientation=cur_batch.orientation,
                    accent_color=cur_batch.accent_color,
                    document_hash_sha256=placeholder_hash,
                    pdf_storage_path="",
                    qr_storage_path="",
                    verification_url=build_verification_url(cert_code),
                    status=CertificateStatus.DRAFT,
                    version=1,
                    is_superseded=False,
                    on_chain_anchored=False,
                )
                db.add(cert)
                db.flush()

                _finalize_certificate_artifacts(
                    db,
                    cert=cert,
                    institution=cur_inst,
                    student=stu,
                    actor_user=actor_user or db.get(User, cur_inst.owner_user_id),
                )
                item_row.certificate_id = cert.id
                item_row.status = BatchItemStatus.GENERATED
                item_row.validation_status = "VALID"
                item_row.error_message = None

            _record_batch_event(
                db,
                batch=cur_batch,
                batch_item_id=item_row.id,
                event_type="ITEM_GENERATED",
                message=f"Generated certificate for row {item_row.row_index} ({item_row.registration_number}).",
            )
            db.commit()
        except (ValueError, IntegrityError, HTTPException, Exception) as exc:
            msg = getattr(exc, "detail", None) or str(exc)
            failed_item = db.get(CertificateIssuanceBatchItem, item.id)
            if failed_item:
                failed_item.status = BatchItemStatus.FAILED
                failed_item.error_message = msg[:500]
            _record_batch_event(
                db,
                batch=db.get(CertificateIssuanceBatch, batch.id),
                batch_item_id=item.id,
                event_type="ITEM_FAILED",
                message=f"Row {item.row_index} failed: {msg[:250]}",
            )
            db.commit()

    final_batch = db.get(CertificateIssuanceBatch, batch.id)
    if not final_batch:
        return None

    _recompute_batch_counts(db, final_batch)
    if final_batch.status != BatchProcessingStatus.CANCELLED:
        if final_batch.successful_records == final_batch.total_records and final_batch.total_records > 0:
            final_batch.status = BatchProcessingStatus.COMPLETED
        elif final_batch.successful_records > 0:
            final_batch.status = BatchProcessingStatus.PARTIALLY_COMPLETED
        else:
            final_batch.status = BatchProcessingStatus.FAILED
        final_batch.completed_at = datetime.now(timezone.utc)
        if halted_by_suspension:
            final_batch.failure_summary = "Halted remaining unprocessed items because institution was suspended mid-batch."

        _record_batch_event(
            db,
            batch=final_batch,
            event_type="BATCH_COMPLETED",
            message=(
                f"Batch {final_batch.batch_code} finished with status {final_batch.status.value}: "
                f"{final_batch.successful_records} succeeded, {final_batch.failed_records} failed, "
                f"{final_batch.skipped_records} skipped."
            ),
        )
        inst_obj = db.get(Institution, final_batch.institution_id)
        if inst_obj:
            notif_type = (
                NotificationType.BULK_GENERATION_COMPLETED
                if final_batch.status == BatchProcessingStatus.COMPLETED
                else NotificationType.BULK_GENERATION_PARTIAL
            )
            create_notification(
                db,
                user_id=inst_obj.owner_user_id,
                institution_id=inst_obj.id,
                notification_type=notif_type,
                title=f"Bulk Generation {final_batch.status.value.replace('_', ' ').title()}",
                message=(
                    f"Batch {final_batch.batch_code}: {final_batch.successful_records}/{final_batch.total_records} "
                    f"generated ({final_batch.failed_records} failed, {final_batch.skipped_records} skipped)."
                ),
            )
        record_audit_log(
            db,
            action="BULK_BATCH_FINISHED",
            entity_type="certificate_issuance_batch",
            entity_id=final_batch.id,
            actor_user_id=final_batch.created_by_user_id,
            metadata={
                "batch_code": final_batch.batch_code,
                "status": final_batch.status.value,
                "successful": final_batch.successful_records,
                "failed": final_batch.failed_records,
                "skipped": final_batch.skipped_records,
            },
        )
    db.commit()
    db.refresh(final_batch)
    return final_batch


def process_pending_batches(db: Session, *, limit: int = 3) -> int:
    queued_ids = list(
        db.scalars(
            select(CertificateIssuanceBatch.id)
            .where(CertificateIssuanceBatch.status == BatchProcessingStatus.QUEUED)
            .order_by(CertificateIssuanceBatch.created_at.asc())
            .limit(limit)
        )
    )
    processed = 0
    for bid in queued_ids:
        if process_single_batch(db, bid) is not None:
            processed += 1
    return processed


def retry_failed_batch_items(
    db: Session,
    *,
    batch: CertificateIssuanceBatch,
    institution: Institution,
    actor_user: User,
    item_ids: list[uuid.UUID] | None = None,
    request: Request | None = None,
) -> CertificateIssuanceBatch:
    _assert_approved_issuing_institution(db, institution, actor_user)
    if batch.status == BatchProcessingStatus.CANCELLED:
        raise HTTPException(status_code=400, detail="Cancelled batches cannot be retried.")

    stmt = select(CertificateIssuanceBatchItem).where(
        CertificateIssuanceBatchItem.batch_id == batch.id,
        CertificateIssuanceBatchItem.status.in_([BatchItemStatus.FAILED, BatchItemStatus.SKIPPED]),
    )
    if item_ids:
        stmt = stmt.where(CertificateIssuanceBatchItem.id.in_(item_ids))
    retry_items = list(db.scalars(stmt))
    if not retry_items:
        raise HTTPException(status_code=400, detail="No failed or skipped items available to retry.")

    for it in retry_items:
        it.status = BatchItemStatus.PENDING
        it.error_message = None
        it.retry_count += 1

    batch.status = BatchProcessingStatus.QUEUED
    batch.completed_at = None
    _record_batch_event(
        db,
        batch=batch,
        actor_user_id=actor_user.id,
        event_type="ITEM_RETRY_QUEUED",
        message=f"Re-queued {len(retry_items)} failed/skipped item(s) for retry.",
    )
    record_audit_log(
        db,
        action="BULK_BATCH_RETRY_QUEUED",
        entity_type="certificate_issuance_batch",
        entity_id=batch.id,
        actor_user_id=actor_user.id,
        actor_role=actor_user.role.value,
        metadata={"batch_code": batch.batch_code, "retry_items": len(retry_items)},
        request=request,
    )
    db.commit()
    return process_single_batch(db, batch.id) or batch


def cancel_batch(
    db: Session,
    *,
    batch: CertificateIssuanceBatch,
    institution: Institution,
    actor_user: User,
    request: Request | None = None,
) -> CertificateIssuanceBatch:
    if batch.institution_id != institution.id:
        raise HTTPException(status_code=403, detail="Cross-institution batch access prohibited.")
    if batch.status == BatchProcessingStatus.CANCELLED:
        return batch

    unprocessed = list(
        db.scalars(
            select(CertificateIssuanceBatchItem).where(
                CertificateIssuanceBatchItem.batch_id == batch.id,
                CertificateIssuanceBatchItem.status.in_([BatchItemStatus.PENDING, BatchItemStatus.GENERATING]),
                CertificateIssuanceBatchItem.certificate_id.is_(None),
            )
        )
    )
    for it in unprocessed:
        it.status = BatchItemStatus.CANCELLED
        it.error_message = "Cancelled before certificate generation."

    batch.status = BatchProcessingStatus.CANCELLED
    batch.cancelled_at = datetime.now(timezone.utc)
    _recompute_batch_counts(db, batch)
    _record_batch_event(
        db,
        batch=batch,
        actor_user_id=actor_user.id,
        event_type="BATCH_CANCELLED",
        message=(
            f"Cancelled {len(unprocessed)} unprocessed item(s). "
            f"Preserved {batch.successful_records} previously generated certificate(s)."
        ),
    )
    record_audit_log(
        db,
        action="BULK_BATCH_CANCELLED",
        entity_type="certificate_issuance_batch",
        entity_id=batch.id,
        actor_user_id=actor_user.id,
        actor_role=actor_user.role.value,
        metadata={"batch_code": batch.batch_code, "cancelled_items": len(unprocessed)},
        request=request,
    )
    db.commit()
    db.refresh(batch)
    return batch


def generate_or_get_batch_zip(
    db: Session,
    *,
    batch: CertificateIssuanceBatch,
    institution: Institution,
    actor_user: User,
    request: Request | None = None,
) -> Path:
    if batch.institution_id != institution.id:
        raise HTTPException(status_code=403, detail="Cross-institution ZIP archive download is prohibited.")

    now = datetime.now(timezone.utc)
    if batch.zip_storage_path and batch.zip_expires_at and batch.zip_expires_at > now:
        try:
            existing_path = resolve_stored_document_path(batch.zip_storage_path)
            return existing_path
        except HTTPException:
            pass

    certs = list(
        db.scalars(
            select(Certificate)
            .where(
                Certificate.batch_id == batch.id,
                Certificate.institution_id == institution.id,
                Certificate.status != CertificateStatus.DRAFT,
            )
            .order_by(Certificate.created_at.asc())
        )
    )
    if not certs:
        raise HTTPException(status_code=400, detail="No finalized certificates exist in this batch for archive download.")

    max_zip_bytes = settings.MAX_ZIP_DOWNLOAD_MB * 1024 * 1024
    zip_buf = io.BytesIO()
    manifest_io = io.StringIO()
    manifest_writer = csv.writer(manifest_io)
    manifest_writer.writerow(
        ["certificate_code", "student_name", "registration_number", "degree_or_course", "status", "sha256", "filename"]
    )

    with zipfile.ZipFile(zip_buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for c in certs:
            stu = db.get(Student, c.student_id)
            pdf_path = resolve_stored_document_path(c.pdf_storage_path)
            pdf_bytes = pdf_path.read_bytes()
            safe_filename = f"{Path(c.certificate_code).name}.pdf"
            zf.writestr(safe_filename, pdf_bytes)
            manifest_writer.writerow(
                [
                    sanitize_csv_cell(c.certificate_code),
                    sanitize_csv_cell(stu.full_name if stu else ""),
                    sanitize_csv_cell(stu.registration_number if stu else ""),
                    sanitize_csv_cell(c.degree_or_course),
                    sanitize_csv_cell(c.status.value),
                    sanitize_csv_cell(c.document_hash_sha256),
                    safe_filename,
                ]
            )
            if zip_buf.tell() > max_zip_bytes:
                raise HTTPException(
                    status_code=400,
                    detail=f"ZIP archive exceeds configured maximum size ({settings.MAX_ZIP_DOWNLOAD_MB} MB).",
                )
        zf.writestr("batch_manifest.csv", manifest_io.getvalue().encode("utf-8"))

    zip_bytes = zip_buf.getvalue()
    zip_rel = Path("batches") / str(institution.id) / f"{batch.batch_code}.zip"
    saved_path = write_private_bytes(relative_path=zip_rel, content=zip_bytes, overwrite=True)

    batch.zip_storage_path = zip_rel.as_posix()
    batch.zip_generated_at = now
    batch.zip_expires_at = now + timedelta(minutes=settings.ZIP_ARCHIVE_TTL_MINUTES)
    batch.zip_size_bytes = len(zip_bytes)
    _record_batch_event(
        db,
        batch=batch,
        actor_user_id=actor_user.id,
        event_type="ZIP_GENERATED",
        message=f"Generated secure ZIP archive ({len(certs)} PDFs, {len(zip_bytes)} bytes).",
    )
    record_audit_log(
        db,
        action="BULK_BATCH_ZIP_DOWNLOADED",
        entity_type="certificate_issuance_batch",
        entity_id=batch.id,
        actor_user_id=actor_user.id,
        actor_role=actor_user.role.value,
        metadata={"batch_code": batch.batch_code, "certificate_count": len(certs), "size_bytes": len(zip_bytes)},
        request=request,
    )
    db.commit()
    return saved_path


def prepare_batch_blockchain_registration(
    db: Session,
    *,
    batch: CertificateIssuanceBatch,
    institution: Institution,
    actor_user: User,
    certificate_ids: list[uuid.UUID] | None = None,
) -> BulkBlockchainPrepareResponse:
    _assert_approved_issuing_institution(db, institution, actor_user)
    items = list(
        db.scalars(
            select(CertificateIssuanceBatchItem)
            .where(CertificateIssuanceBatchItem.batch_id == batch.id)
            .order_by(CertificateIssuanceBatchItem.row_index.asc())
        )
    )

    eligible_list: list[BulkBlockchainCandidateRead] = []
    ineligible_list: list[BulkBlockchainCandidateRead] = []
    sample_prep: dict | None = None

    for it in items:
        if not it.certificate_id:
            ineligible_list.append(
                BulkBlockchainCandidateRead(
                    certificate_id=it.id,
                    certificate_code=f"ROW-{it.row_index}",
                    student_name=it.student_full_name,
                    registration_number=it.registration_number,
                    eligible=False,
                    reason=it.error_message or f"Batch item status is {it.status.value} (no finalized certificate).",
                    status=it.status.value,
                )
            )
            continue

        if certificate_ids and it.certificate_id not in certificate_ids:
            continue

        cert = db.get(Certificate, it.certificate_id)
        if not cert:
            continue
        if cert.status in (CertificateStatus.BLOCKCHAIN_REGISTERED, CertificateStatus.REVOKED) or cert.is_superseded:
            ineligible_list.append(
                BulkBlockchainCandidateRead(
                    certificate_id=cert.id,
                    certificate_code=cert.certificate_code,
                    student_name=it.student_full_name,
                    registration_number=it.registration_number,
                    eligible=False,
                    reason=f"Certificate is already {cert.status.value}.",
                    status=cert.status.value,
                )
            )
            continue

        try:
            prep = prepare_certificate_registration(db, cert=cert, institution=institution, actor_user=actor_user)
            sample_prep = sample_prep or prep
            eligible_list.append(
                BulkBlockchainCandidateRead(
                    certificate_id=cert.id,
                    certificate_code=cert.certificate_code,
                    student_name=it.student_full_name,
                    registration_number=it.registration_number,
                    on_chain_certificate_id=prep["on_chain_certificate_id"],
                    document_hash_bytes32=prep["document_hash_bytes32"],
                    eligible=True,
                    status=cert.status.value,
                )
            )
        except HTTPException as exc:
            ineligible_list.append(
                BulkBlockchainCandidateRead(
                    certificate_id=cert.id,
                    certificate_code=cert.certificate_code,
                    student_name=it.student_full_name,
                    registration_number=it.registration_number,
                    eligible=False,
                    reason=exc.detail,
                    status=cert.status.value,
                )
            )

    if not sample_prep and not eligible_list:
        # Still provide clear diagnostics; if institution wallet itself is unverified/unauthorized, raise 400/403 so caller knows!
        if not institution.wallet_verified or not institution.wallet_address:
            raise HTTPException(status_code=400, detail="Verify institution wallet ownership before bulk blockchain registration.")
        if not institution.blockchain_authorized:
            raise HTTPException(status_code=403, detail="Institution wallet is not authorized on CertificateRegistry smart contract.")

    from app.services.blockchain_client import load_deployment_config

    cfg = load_deployment_config()
    return BulkBlockchainPrepareResponse(
        batch_id=batch.id,
        batch_code=batch.batch_code,
        contract_address=sample_prep["contract_address"] if sample_prep else cfg.contract_address,
        chain_id=sample_prep["chain_id"] if sample_prep else cfg.chain_id,
        network_name=sample_prep["network_name"] if sample_prep else cfg.network_name,
        issuer_wallet=sample_prep["issuer_wallet"] if sample_prep else (institution.wallet_address or ""),
        confirmations_required_count=len(eligible_list),
        estimated_gas_per_tx=(sample_prep.get("estimated_gas") or 165000) if sample_prep else 165000,
        abi=sample_prep["abi"] if sample_prep else cfg.abi,
        eligible_items=eligible_list,
        ineligible_items=ineligible_list,
    )


def submit_batch_blockchain_transactions(
    db: Session,
    *,
    batch: CertificateIssuanceBatch,
    institution: Institution,
    actor_user: User,
    tx_inputs: list,
    request: Request | None = None,
) -> dict:
    results = []
    confirmed_cnt = 0
    failed_cnt = 0
    pending_cnt = 0

    for entry in tx_inputs:
        cert = db.get(Certificate, entry.certificate_id)
        if not cert or cert.institution_id != institution.id or cert.batch_id != batch.id:
            results.append({"certificate_id": str(entry.certificate_id), "status": "SKIPPED", "error": "Certificate not in batch."})
            failed_cnt += 1
            continue
        item = db.scalar(
            select(CertificateIssuanceBatchItem).where(
                CertificateIssuanceBatchItem.batch_id == batch.id,
                CertificateIssuanceBatchItem.certificate_id == cert.id,
            )
        )
        try:
            tx_row = submit_certificate_tx(
                db,
                cert=cert,
                institution=institution,
                actor_user=actor_user,
                tx_hash=entry.tx_hash,
                sender_wallet=entry.sender_wallet,
                request=request,
            )
            tx_row.batch_id = batch.id
            if item:
                if tx_row.status == BlockchainTransactionStatus.CONFIRMED:
                    item.status = BatchItemStatus.BLOCKCHAIN_CONFIRMED
                    confirmed_cnt += 1
                elif tx_row.status in (BlockchainTransactionStatus.FAILED, BlockchainTransactionStatus.RECONCILIATION_REQUIRED):
                    item.status = BatchItemStatus.FAILED
                    item.error_message = tx_row.failure_reason
                    failed_cnt += 1
                else:
                    item.status = BatchItemStatus.BLOCKCHAIN_SUBMITTED
                    pending_cnt += 1
            db.commit()
            results.append(
                {
                    "certificate_id": str(cert.id),
                    "certificate_code": cert.certificate_code,
                    "tx_hash": tx_row.tx_hash,
                    "status": tx_row.status.value,
                    "block_number": tx_row.block_number,
                    "failure_reason": tx_row.failure_reason,
                }
            )
        except HTTPException as exc:
            failed_cnt += 1
            results.append(
                {
                    "certificate_id": str(cert.id),
                    "certificate_code": cert.certificate_code,
                    "status": "FAILED",
                    "error": exc.detail,
                }
            )

    _recompute_batch_counts(db, batch)
    _record_batch_event(
        db,
        batch=batch,
        actor_user_id=actor_user.id,
        event_type="BLOCKCHAIN_BATCH_RECORDED",
        message=f"Recorded {len(tx_inputs)} blockchain tx(s): {confirmed_cnt} confirmed, {pending_cnt} confirming, {failed_cnt} failed.",
    )
    if confirmed_cnt > 0 and failed_cnt == 0 and pending_cnt == 0:
        create_notification(
            db,
            user_id=institution.owner_user_id,
            institution_id=institution.id,
            notification_type=NotificationType.BULK_BLOCKCHAIN_COMPLETED,
            title="Bulk Blockchain Registration Completed",
            message=f"Batch {batch.batch_code}: {confirmed_cnt} certificate registration transaction(s) confirmed on-chain.",
        )
    record_audit_log(
        db,
        action="BULK_BLOCKCHAIN_SUBMISSION",
        entity_type="certificate_issuance_batch",
        entity_id=batch.id,
        actor_user_id=actor_user.id,
        actor_role=actor_user.role.value,
        metadata={"batch_code": batch.batch_code, "confirmed": confirmed_cnt, "failed": failed_cnt, "pending": pending_cnt},
        request=request,
    )
    db.commit()
    return {
        "batch_id": str(batch.id),
        "confirmed": confirmed_cnt,
        "pending": pending_cnt,
        "failed": failed_cnt,
        "results": results,
    }


def to_batch_summary(db: Session, batch: CertificateIssuanceBatch) -> BatchSummaryRead:
    inst = db.get(Institution, batch.institution_id)
    tx_rows = list(db.scalars(select(BlockchainTransaction).where(BlockchainTransaction.batch_id == batch.id)))
    items = list(db.scalars(select(CertificateIssuanceBatchItem).where(CertificateIssuanceBatchItem.batch_id == batch.id)))

    # Fallback: match transactions via certificate_id if batch_id wasn't tagged before submit
    cert_ids = [i.certificate_id for i in items if i.certificate_id]
    if cert_ids and not tx_rows:
        tx_rows = list(
            db.scalars(
                select(BlockchainTransaction).where(
                    BlockchainTransaction.certificate_id.in_(cert_ids),
                    BlockchainTransaction.transaction_type == BlockchainTransactionType.REGISTER_CERTIFICATE,
                )
            )
        )

    return BatchSummaryRead(
        id=batch.id,
        batch_code=batch.batch_code,
        institution_id=batch.institution_id,
        institution_name=inst.name if inst else None,
        source_type=batch.source_type,
        original_filename=batch.original_filename,
        certificate_type=batch.certificate_type,
        template_id=batch.template_id,
        template_version=batch.template_version,
        orientation=batch.orientation,
        accent_color=batch.accent_color,
        status=batch.status,
        total_records=batch.total_records,
        successful_records=batch.successful_records,
        failed_records=batch.failed_records,
        skipped_records=batch.skipped_records,
        cancelled_records=batch.cancelled_records,
        blockchain_awaiting_signature=sum(1 for i in items if i.certificate_id and i.status == BatchItemStatus.GENERATED),
        blockchain_submitted=sum(1 for t in tx_rows if t.status == BlockchainTransactionStatus.SUBMITTED),
        blockchain_confirming=sum(1 for t in tx_rows if t.status == BlockchainTransactionStatus.CONFIRMING),
        blockchain_confirmed=sum(1 for t in tx_rows if t.status == BlockchainTransactionStatus.CONFIRMED),
        blockchain_failed=sum(1 for t in tx_rows if t.status == BlockchainTransactionStatus.FAILED),
        blockchain_reconciliation_required=sum(1 for t in tx_rows if t.status == BlockchainTransactionStatus.RECONCILIATION_REQUIRED),
        started_at=batch.started_at,
        completed_at=batch.completed_at,
        cancelled_at=batch.cancelled_at,
        failure_summary=batch.failure_summary,
        has_zip=bool(batch.zip_storage_path),
        zip_size_bytes=batch.zip_size_bytes,
        created_at=batch.created_at,
        updated_at=batch.updated_at,
    )


def to_batch_detail(db: Session, batch: CertificateIssuanceBatch) -> BatchDetailRead:
    summary = to_batch_summary(db, batch)
    items_out: list[BatchItemRead] = []
    for it in batch.items:
        cert = db.get(Certificate, it.certificate_id) if it.certificate_id else None
        items_out.append(
            BatchItemRead(
                id=it.id,
                batch_id=it.batch_id,
                row_index=it.row_index,
                student_id=it.student_id,
                certificate_id=it.certificate_id,
                certificate_code=cert.certificate_code if cert else None,
                certificate_status=cert.status.value if cert else None,
                tx_hash=cert.blockchain_tx_hash if cert else None,
                registration_number=it.registration_number,
                student_full_name=it.student_full_name,
                department=it.department,
                degree_or_course=it.degree_or_course,
                specialization=it.specialization,
                certificate_type=it.certificate_type,
                certificate_title=it.certificate_title,
                graduation_year=it.graduation_year,
                issue_date=it.issue_date,
                academic_achievement=it.academic_achievement,
                signatory_name=it.signatory_name,
                signatory_designation=it.signatory_designation,
                validation_status=it.validation_status,
                validation_errors_json=it.validation_errors_json,
                status=it.status,
                error_message=it.error_message,
                retry_count=it.retry_count,
                created_at=it.created_at,
                updated_at=it.updated_at,
            )
        )
    events_out = [BatchEventRead.model_validate(ev) for ev in batch.events]
    return BatchDetailRead(
        **summary.model_dump(),
        shared_config_json=batch.shared_config_json,
        items=items_out,
        events=events_out,
    )


def export_batch_csv_report(db: Session, *, batch: CertificateIssuanceBatch, kind: str) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out)
    if kind == "failed":
        writer.writerow(["row_index", "registration_number", "student_full_name", "status", "error_message"])
        for it in batch.items:
            if it.status in (BatchItemStatus.FAILED, BatchItemStatus.SKIPPED, BatchItemStatus.CANCELLED):
                writer.writerow(
                    [
                        it.row_index,
                        sanitize_csv_cell(it.registration_number),
                        sanitize_csv_cell(it.student_full_name),
                        it.status.value,
                        sanitize_csv_cell(it.error_message or ""),
                    ]
                )
    elif kind == "blockchain":
        writer.writerow(["row_index", "certificate_code", "registration_number", "certificate_status", "tx_hash", "block_number"])
        for it in batch.items:
            if it.certificate_id:
                c = db.get(Certificate, it.certificate_id)
                writer.writerow(
                    [
                        it.row_index,
                        sanitize_csv_cell(c.certificate_code if c else ""),
                        sanitize_csv_cell(it.registration_number),
                        sanitize_csv_cell(c.status.value if c else ""),
                        sanitize_csv_cell(c.blockchain_tx_hash if c else ""),
                        c.blockchain_block_number if c and c.blockchain_block_number else "",
                    ]
                )
    else:
        writer.writerow(
            ["batch_code", "row_index", "registration_number", "student_full_name", "certificate_code", "item_status", "error_message"]
        )
        for it in batch.items:
            c = db.get(Certificate, it.certificate_id) if it.certificate_id else None
            writer.writerow(
                [
                    sanitize_csv_cell(batch.batch_code),
                    it.row_index,
                    sanitize_csv_cell(it.registration_number),
                    sanitize_csv_cell(it.student_full_name),
                    sanitize_csv_cell(c.certificate_code if c else ""),
                    it.status.value,
                    sanitize_csv_cell(it.error_message or ""),
                ]
            )
    return out.getvalue().encode("utf-8")

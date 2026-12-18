import csv
import io
import json
from pathlib import Path
import re
from fastapi import HTTPException, UploadFile, status
from openpyxl import Workbook, load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.enums import StudentAcademicStatus, StudentLinkStatus
from app.models.institution import Institution
from app.models.student import Student, StudentImportBatch
from app.models.user import User
from app.schemas.student import (
    StudentImportConfirmRequest,
    StudentImportConfirmResponse,
    StudentImportPreviewResponse,
    StudentImportPreviewRow,
)
from app.services.audit_service import record_audit_log
from app.services.malware_service import scan_and_enforce_upload

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

TARGET_FIELDS = [
    "full_name",
    "registration_number",
    "roll_number",
    "email",
    "department",
    "program",
    "specialization",
    "academic_year",
    "enrollment_year",
    "graduation_year",
    "academic_status",
    "cgpa_or_percentage",
    "honors_or_distinctions",
]

HEADER_ALIASES = {
    "full_name": {"full_name", "student_name", "name", "student name", "full name"},
    "registration_number": {"registration_number", "reg_no", "reg no", "registration no", "registration number"},
    "roll_number": {"roll_number", "roll_no", "roll no", "roll number"},
    "email": {"email", "email_address", "email address", "student_email"},
    "department": {"department", "dept"},
    "program": {"program", "degree", "course", "degree_or_program", "degree or program"},
    "specialization": {"specialization", "major", "stream"},
    "academic_year": {"academic_year", "academic year", "batch"},
    "enrollment_year": {"enrollment_year", "admission_year", "admission year", "enrollment year"},
    "graduation_year": {"graduation_year", "graduation year", "passout_year", "passing_year"},
    "academic_status": {"academic_status", "status", "academic status"},
    "cgpa_or_percentage": {"cgpa_or_percentage", "cgpa", "percentage", "gpa"},
    "honors_or_distinctions": {"honors_or_distinctions", "honors", "distinctions"},
}


def sanitize_csv_cell(value: object) -> str:
    """Escape leading spreadsheet formula triggers when generating exports."""
    text = "" if value is None else str(value)
    if text.startswith(FORMULA_PREFIXES):
        return "'" + text
    return text


def _has_formula_injection(value: object) -> bool:
    if value is None:
        return False
    text = str(value).lstrip()
    return bool(text) and text.startswith(("=", "@", "\t", "\r")) or (
        text.startswith(("+", "-")) and not re.fullmatch(r"[+-]?\d+(\.\d+)?", text)
    )


def build_sample_template_xlsx() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Students"
    ws.append(TARGET_FIELDS)
    ws.append(
        [
            "Aarav Kulkarni",
            "DEMO-2026-CS-001",
            "CS26001",
            "aarav.kulkarni@example.edu",
            "Computer Science and Engineering",
            "B.Tech Computer Science",
            "Distributed Systems",
            "2022-2026",
            2022,
            2026,
            "ACTIVE",
            "8.95 CGPA",
            "First Class with Distinction",
        ]
    )
    ws.append(
        [
            "Diya Nair",
            "DEMO-2025-EC-014",
            "EC25014",
            "diya.nair@example.edu",
            "Electronics and Communication",
            "B.Tech ECE",
            "Embedded Systems",
            "2021-2025",
            2021,
            2025,
            "GRADUATED",
            "9.12 CGPA",
            "Dean's Merit List",
        ]
    )
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_error_report_csv(error_rows: list[dict]) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["row_number", "registration_number", "full_name", "email", "errors"])
    for item in error_rows:
        data = item.get("data") or item
        writer.writerow(
            [
                item.get("row_number", ""),
                sanitize_csv_cell(data.get("registration_number", "")),
                sanitize_csv_cell(data.get("full_name", "")),
                sanitize_csv_cell(data.get("email", "")),
                sanitize_csv_cell("; ".join(item.get("errors", []))),
            ]
        )
    return out.getvalue().encode("utf-8")


async def _parse_spreadsheet_bytes(
    upload: UploadFile,
    *,
    db: Session | None = None,
    institution_id=None,
) -> tuple[str, str, list[str], list[dict[str, object]]]:
    filename = Path(upload.filename or "import").name.strip()
    ext = Path(filename).suffix.lower()
    if ext not in (".xlsx", ".csv"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported spreadsheet format. Only .xlsx and .csv files are permitted.",
        )

    max_bytes = settings.max_upload_size_bytes
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(65536)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"Spreadsheet exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
            )
        chunks.append(chunk)

    raw = b"".join(chunks)
    if not raw:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded spreadsheet is empty.")

    scan_and_enforce_upload(
        content=raw,
        original_filename=filename,
        mime_type=upload.content_type
        or ("text/csv" if ext == ".csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        entity_type="student_import_spreadsheet",
        db=db,
        institution_id=institution_id,
    )

    if ext == ".xlsx":
        if not raw.startswith(b"PK\x03\x04"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid .xlsx file signature.",
            )
        try:
            wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
            ws = wb.active
            rows_iter = ws.iter_rows(values_only=True)
            header_row = next(rows_iter, None)
            if not header_row:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Spreadsheet has no header row.")
            columns = [str(col).strip() if col is not None else f"column_{idx}" for idx, col in enumerate(header_row)]
            records: list[dict[str, object]] = []
            for row_values in rows_iter:
                if len(records) >= settings.MAX_IMPORT_ROWS:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Import exceeds maximum limit of {settings.MAX_IMPORT_ROWS} rows.",
                    )
                if all(v is None or str(v).strip() == "" for v in row_values):
                    continue
                record = {
                    columns[idx]: (row_values[idx] if idx < len(row_values) else None)
                    for idx in range(len(columns))
                }
                records.append(record)
            return filename, "xlsx", columns, records
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unable to parse .xlsx workbook. Ensure it is a valid Excel file.",
            ) from exc

    # CSV parsing
    if b"\x00" in raw:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid binary content in CSV file.")
    try:
        text_content = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text_content = raw.decode("latin-1")
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV encoding not supported.") from exc

    reader = csv.DictReader(io.StringIO(text_content))
    if not reader.fieldnames:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV file is missing a header row.")
    columns = [c.strip() for c in reader.fieldnames if c is not None]
    records = []
    for row in reader:
        if len(records) >= settings.MAX_IMPORT_ROWS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Import exceeds maximum limit of {settings.MAX_IMPORT_ROWS} rows.",
            )
        if all(v is None or str(v).strip() == "" for v in row.values()):
            continue
        records.append({(k.strip() if k else ""): v for k, v in row.items()})
    return filename, "csv", columns, records


def _suggest_mapping(columns: list[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    normalized_cols = {col.lower().strip(): col for col in columns}
    for target, aliases in HEADER_ALIASES.items():
        for alias in aliases:
            if alias in normalized_cols:
                mapping[target] = normalized_cols[alias]
                break
    return mapping


def _validate_student_dict(
    *,
    raw_data: dict,
    existing_regnos: set[str],
    seen_in_file: set[str],
) -> tuple[dict, list[str], bool]:
    errors: list[str] = []
    cleaned: dict[str, object] = {}

    for field in TARGET_FIELDS:
        val = raw_data.get(field)
        if _has_formula_injection(val):
            errors.append(f"Unsafe spreadsheet formula detected in '{field}'.")
        cleaned[field] = "" if val is None else str(val).strip()

    reg_no = str(cleaned["registration_number"])
    full_name = str(cleaned["full_name"])
    email = str(cleaned["email"]).lower()
    department = str(cleaned["department"])
    program = str(cleaned["program"])

    if len(full_name) < 2:
        errors.append("Full name is required (min 2 characters).")
    if len(reg_no) < 2:
        errors.append("Registration number is required (min 2 characters).")
    if not EMAIL_REGEX.match(email):
        errors.append("Invalid or missing email address.")
    if len(department) < 2:
        errors.append("Department is required.")
    if len(program) < 2:
        errors.append("Degree or program is required.")

    cleaned["email"] = email

    def parse_year(field_name: str) -> int | None:
        raw_val = cleaned[field_name]
        if raw_val == "":
            return None
        try:
            year_int = int(float(str(raw_val)))
        except ValueError:
            errors.append(f"Invalid {field_name.replace('_', ' ')}: '{raw_val}'.")
            return None
        if year_int < 1950 or year_int > 2100:
            errors.append(f"{field_name.replace('_', ' ')} out of range (1950-2100): {year_int}.")
            return None
        return year_int

    enroll_yr = parse_year("enrollment_year")
    grad_yr = parse_year("graduation_year")
    if enroll_yr is not None and grad_yr is not None and grad_yr < enroll_yr:
        errors.append("Graduation year cannot be earlier than enrollment year.")

    cleaned["enrollment_year"] = enroll_yr
    cleaned["graduation_year"] = grad_yr

    raw_status = str(cleaned.get("academic_status") or "ACTIVE").upper()
    valid_statuses = {s.value for s in StudentAcademicStatus}
    if raw_status not in valid_statuses:
        errors.append(f"Invalid academic_status '{raw_status}'.")
    else:
        cleaned["academic_status"] = raw_status

    is_duplicate = False
    if reg_no:
        if reg_no in existing_regnos:
            is_duplicate = True
            errors.append(f"Duplicate registration number '{reg_no}' already exists in institution.")
        elif reg_no in seen_in_file:
            is_duplicate = True
            errors.append(f"Duplicate registration number '{reg_no}' appears multiple times in file.")
        seen_in_file.add(reg_no)

    for opt in (
        "roll_number",
        "specialization",
        "academic_year",
        "cgpa_or_percentage",
        "honors_or_distinctions",
    ):
        if cleaned[opt] == "":
            cleaned[opt] = None

    return cleaned, errors, is_duplicate


async def preview_student_import(
    *,
    db: Session,
    institution: Institution,
    upload: UploadFile,
    column_mapping_json: str | None = None,
) -> StudentImportPreviewResponse:
    filename, file_format, columns, records = await _parse_spreadsheet_bytes(
        upload, db=db, institution_id=institution.id
    )
    mapping = _suggest_mapping(columns)
    if column_mapping_json:
        try:
            custom_map = json.loads(column_mapping_json)
            if isinstance(custom_map, dict):
                mapping.update({k: v for k, v in custom_map.items() if k in TARGET_FIELDS and v in columns})
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail="Invalid column_mapping JSON.") from exc

    existing_regnos = set(
        db.scalars(select(Student.registration_number).where(Student.institution_id == institution.id))
    )
    seen_in_file: set[str] = set()
    preview_rows: list[StudentImportPreviewRow] = []

    for idx, record in enumerate(records, start=2):
        mapped = {target: record.get(mapping.get(target, target)) for target in TARGET_FIELDS}
        cleaned, errors, is_dup = _validate_student_dict(
            raw_data=mapped,
            existing_regnos=existing_regnos,
            seen_in_file=seen_in_file,
        )
        preview_rows.append(
            StudentImportPreviewRow(
                row_number=idx,
                data=cleaned,
                errors=errors,
                is_duplicate=is_dup,
                is_valid=len(errors) == 0,
            )
        )

    valid_count = sum(1 for r in preview_rows if r.is_valid)
    duplicate_count = sum(1 for r in preview_rows if r.is_duplicate)
    invalid_count = len(preview_rows) - valid_count

    return StudentImportPreviewResponse(
        filename=filename,
        file_format=file_format,
        columns=columns,
        suggested_mapping=mapping,
        total_rows=len(preview_rows),
        valid_count=valid_count,
        invalid_count=invalid_count,
        duplicate_count=duplicate_count,
        rows=preview_rows,
    )


def confirm_student_import(
    *,
    db: Session,
    institution: Institution,
    actor_user: User,
    payload: StudentImportConfirmRequest,
    request=None,
) -> StudentImportConfirmResponse:
    if len(payload.rows) > settings.MAX_IMPORT_ROWS:
        raise HTTPException(
            status_code=400,
            detail=f"Import exceeds maximum limit of {settings.MAX_IMPORT_ROWS} rows.",
        )

    existing_regnos = set(
        db.scalars(select(Student.registration_number).where(Student.institution_id == institution.id))
    )
    seen_in_file: set[str] = set()
    error_rows: list[dict] = []

    batch = StudentImportBatch(
        institution_id=institution.id,
        uploaded_by_user_id=actor_user.id,
        original_filename=payload.filename[:255],
        file_format=payload.file_format[:16],
        total_rows=len(payload.rows),
    )
    db.add(batch)
    db.flush()

    imported_count = 0
    for row in payload.rows:
        raw_dict = row.model_dump()
        cleaned, errors, _ = _validate_student_dict(
            raw_data=raw_dict,
            existing_regnos=existing_regnos,
            seen_in_file=seen_in_file,
        )
        if errors:
            error_rows.append({"row_number": row.row_number, "data": cleaned, "errors": errors})
            continue

        student = Student(
            institution_id=institution.id,
            import_batch_id=batch.id,
            registration_number=str(cleaned["registration_number"]),
            roll_number=cleaned["roll_number"],
            full_name=str(cleaned["full_name"]),
            email=str(cleaned["email"]),
            department=str(cleaned["department"]),
            program=str(cleaned["program"]),
            specialization=cleaned["specialization"],
            academic_year=cleaned["academic_year"],
            enrollment_year=cleaned["enrollment_year"],
            graduation_year=cleaned["graduation_year"],
            academic_status=StudentAcademicStatus(str(cleaned["academic_status"])),
            is_archived=False,
            cgpa_or_percentage=cleaned["cgpa_or_percentage"],
            honors_or_distinctions=cleaned["honors_or_distinctions"],
            link_status=StudentLinkStatus.UNLINKED,
        )
        db.add(student)
        imported_count += 1

    batch.imported_rows = imported_count
    batch.skipped_rows = len(error_rows)
    batch.error_rows_json = error_rows or None

    record_audit_log(
        db,
        action="STUDENT_BULK_IMPORTED",
        entity_type="student_import_batch",
        entity_id=batch.id,
        actor_user_id=actor_user.id,
        actor_role=actor_user.role.value,
        metadata={
            "institution_id": str(institution.id),
            "total_rows": len(payload.rows),
            "imported_rows": imported_count,
            "skipped_rows": len(error_rows),
        },
        request=request,
    )
    db.commit()

    return StudentImportConfirmResponse(
        batch_id=batch.id,
        total_rows=len(payload.rows),
        imported_rows=imported_count,
        skipped_rows=len(error_rows),
        error_rows=error_rows,
    )

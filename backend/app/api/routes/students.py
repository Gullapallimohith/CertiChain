from datetime import datetime, timedelta, timezone
import hashlib
from pathlib import Path
import secrets
import uuid
from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_institution, get_current_user, require_roles
from app.database.session import get_db
from app.models.enums import (
    NotificationType,
    StudentAcademicStatus,
    StudentLinkStatus,
    UserRole,
)
from app.models.institution import Institution
from app.models.student import Student
from app.models.user import User
from app.schemas.student import (
    StudentCreate,
    StudentImportConfirmRequest,
    StudentImportConfirmResponse,
    StudentImportPreviewResponse,
    StudentLinkInviteResponse,
    StudentListResponse,
    StudentRead,
    StudentUpdate,
    StudentVerifyLinkRequest,
)
from app.core.config import settings
from app.services.audit_service import record_audit_log
from app.services.email_service import queue_email
from app.services.notification_service import create_notification
from app.services.storage_service import resolve_stored_document_path, save_image_asset
from app.services.student_import_service import (
    build_error_report_csv,
    build_sample_template_xlsx,
    confirm_student_import,
    preview_student_import,
)

router = APIRouter(prefix="/students", tags=["Students"])


def _to_student_read(student: Student) -> StudentRead:
    data = StudentRead.model_validate(student)
    data.has_photo = bool(student.photo_storage_path)
    return data


@router.get("", response_model=list[StudentRead])
def list_students(
    current_user: User = Depends(require_roles(UserRole.INSTITUTION, UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> list[StudentRead]:
    if current_user.role == UserRole.INSTITUTION:
        institution = get_current_institution(current_user=current_user, db=db)
        stmt = (
            select(Student)
            .where(Student.institution_id == institution.id, Student.is_archived.is_(False))
            .order_by(Student.created_at.desc())
        )
        return [_to_student_read(s) for s in db.scalars(stmt)]

    stmt = select(Student).where(Student.user_id == current_user.id, Student.is_archived.is_(False))
    return [_to_student_read(s) for s in db.scalars(stmt)]


@router.get("/me/profile", response_model=list[StudentRead])
def get_my_student_profiles(
    current_user: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> list[StudentRead]:
    stmt = (
        select(Student)
        .where(Student.user_id == current_user.id, Student.is_archived.is_(False))
        .order_by(Student.created_at.desc())
    )
    return [_to_student_read(s) for s in db.scalars(stmt)]


@router.get("/directory", response_model=StudentListResponse)
def get_student_directory(
    search: str | None = Query(default=None),
    department: str | None = Query(default=None),
    program: str | None = Query(default=None),
    graduation_year: int | None = Query(default=None),
    academic_status: StudentAcademicStatus | None = Query(default=None),
    include_archived: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    institution: Institution = Depends(get_current_institution),
    db: Session = Depends(get_db),
) -> StudentListResponse:
    base_stmt = select(Student).where(Student.institution_id == institution.id)
    if not include_archived:
        base_stmt = base_stmt.where(Student.is_archived.is_(False))
    if department:
        base_stmt = base_stmt.where(Student.department == department)
    if program:
        base_stmt = base_stmt.where(Student.program == program)
    if graduation_year is not None:
        base_stmt = base_stmt.where(Student.graduation_year == graduation_year)
    if academic_status:
        base_stmt = base_stmt.where(Student.academic_status == academic_status)
    if search and search.strip():
        q = f"%{search.strip()}%"
        base_stmt = base_stmt.where(
            or_(
                Student.full_name.ilike(q),
                Student.registration_number.ilike(q),
                Student.roll_number.ilike(q),
                Student.email.ilike(q),
            )
        )

    total = db.scalar(select(func.count()).select_from(base_stmt.subquery())) or 0
    rows = list(
        db.scalars(
            base_stmt.order_by(Student.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )

    stats = {
        "total_students": db.scalar(
            select(func.count(Student.id)).where(
                Student.institution_id == institution.id, Student.is_archived.is_(False)
            )
        )
        or 0,
        "active_students": db.scalar(
            select(func.count(Student.id)).where(
                Student.institution_id == institution.id,
                Student.is_archived.is_(False),
                Student.academic_status == StudentAcademicStatus.ACTIVE,
            )
        )
        or 0,
        "graduated_students": db.scalar(
            select(func.count(Student.id)).where(
                Student.institution_id == institution.id,
                Student.is_archived.is_(False),
                Student.academic_status == StudentAcademicStatus.GRADUATED,
            )
        )
        or 0,
        "archived_students": db.scalar(
            select(func.count(Student.id)).where(
                Student.institution_id == institution.id,
                Student.is_archived.is_(True),
            )
        )
        or 0,
    }

    departments = list(
        db.scalars(
            select(Student.department)
            .where(Student.institution_id == institution.id)
            .distinct()
            .order_by(Student.department.asc())
        )
    )
    programs = list(
        db.scalars(
            select(Student.program)
            .where(Student.institution_id == institution.id)
            .distinct()
            .order_by(Student.program.asc())
        )
    )

    return StudentListResponse(
        items=[_to_student_read(s) for s in rows],
        total=total,
        page=page,
        page_size=page_size,
        stats=stats,
        departments=departments,
        programs=programs,
    )


@router.get("/import/template")
def download_student_import_template(
    _: Institution = Depends(get_current_institution),
) -> Response:
    xlsx_bytes = build_sample_template_xlsx()
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="certichain_student_import_template.xlsx"'},
    )


@router.post("/import/preview", response_model=StudentImportPreviewResponse)
async def preview_import_students(
    file: UploadFile = File(...),
    column_mapping: str | None = Form(default=None),
    institution: Institution = Depends(get_current_institution),
    db: Session = Depends(get_db),
) -> StudentImportPreviewResponse:
    return await preview_student_import(
        db=db,
        institution=institution,
        upload=file,
        column_mapping_json=column_mapping,
    )


@router.post("/import/confirm", response_model=StudentImportConfirmResponse)
def confirm_import_students(
    payload: StudentImportConfirmRequest,
    request: Request,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> StudentImportConfirmResponse:
    return confirm_student_import(
        db=db,
        institution=institution,
        actor_user=current_user,
        payload=payload,
        request=request,
    )


@router.post("/import/error-report")
def download_import_error_report(
    error_rows: list[dict] = Body(...),
    _: Institution = Depends(get_current_institution),
) -> Response:
    csv_bytes = build_error_report_csv(error_rows)
    return Response(
        content=csv_bytes,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="student_import_errors.csv"'},
    )


@router.post("/verify-link", response_model=StudentRead)
def verify_student_account_link(
    payload: StudentVerifyLinkRequest,
    request: Request,
    current_user: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> StudentRead:
    token_hash = hashlib.sha256(payload.token.strip().encode("utf-8")).hexdigest()
    reg_no = payload.registration_number.strip()
    student = db.scalar(
        select(Student).where(
            Student.link_token_hash == token_hash,
            Student.registration_number == reg_no,
            Student.is_archived.is_(False),
        )
    )
    if not student:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid verification token or registration number.",
        )
    now = datetime.now(timezone.utc)
    if student.link_invited_at:
        invited_at = (
            student.link_invited_at
            if student.link_invited_at.tzinfo
            else student.link_invited_at.replace(tzinfo=timezone.utc)
        )
        if invited_at + timedelta(hours=max(1, settings.STUDENT_LINK_TOKEN_EXPIRE_HOURS)) <= now:
            student.link_token_hash = None
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Student verification token has expired. Request a new invitation from your institution.",
            )
    if student.user_id and student.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This student record is already linked to another verified account.",
        )

    student.user_id = current_user.id
    student.link_status = StudentLinkStatus.VERIFIED
    student.link_token_hash = None
    student.link_verified_at = now

    create_notification(
        db,
        user_id=current_user.id,
        institution_id=student.institution_id,
        notification_type=NotificationType.STUDENT_ACCOUNT_LINKED,
        title="Student Account Linked",
        message=f"Your CertiChain account is now verified and linked to registration number {student.registration_number}.",
    )
    record_audit_log(
        db,
        action="STUDENT_ACCOUNT_LINKED",
        entity_type="student",
        entity_id=student.id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        metadata={
            "institution_id": str(student.institution_id),
            "registration_number": student.registration_number,
        },
        request=request,
    )
    db.commit()
    db.refresh(student)
    return _to_student_read(student)


@router.post("", response_model=StudentRead, status_code=status.HTTP_201_CREATED)
def create_student(
    payload: StudentCreate,
    request: Request,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> StudentRead:
    reg_no = payload.registration_number.strip()
    existing = db.scalar(
        select(Student).where(
            Student.institution_id == institution.id,
            Student.registration_number == reg_no,
        )
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A student with this registration number already exists in your institution.",
        )

    # Never auto-link accounts based on unverified email addresses.
    student = Student(
        institution_id=institution.id,
        user_id=None,
        registration_number=reg_no,
        roll_number=payload.roll_number.strip() if payload.roll_number else None,
        full_name=payload.full_name.strip(),
        email=payload.email.strip().lower(),
        department=payload.department.strip(),
        program=payload.program.strip(),
        specialization=payload.specialization.strip() if payload.specialization else None,
        academic_year=payload.academic_year.strip() if payload.academic_year else None,
        enrollment_year=payload.enrollment_year,
        graduation_year=payload.graduation_year,
        academic_status=payload.academic_status,
        is_archived=False,
        cgpa_or_percentage=payload.cgpa_or_percentage.strip() if payload.cgpa_or_percentage else None,
        honors_or_distinctions=payload.honors_or_distinctions.strip() if payload.honors_or_distinctions else None,
        link_status=StudentLinkStatus.UNLINKED,
    )
    db.add(student)
    db.flush()

    record_audit_log(
        db,
        action="STUDENT_CREATED",
        entity_type="student",
        entity_id=student.id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        metadata={"institution_id": str(institution.id), "registration_number": reg_no},
        request=request,
    )
    db.commit()
    db.refresh(student)
    return _to_student_read(student)


@router.put("/{student_id}", response_model=StudentRead)
def update_student(
    student_id: uuid.UUID,
    payload: StudentUpdate,
    request: Request,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> StudentRead:
    student = db.get(Student, student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student record not found.")
    if student.institution_id != institution.id:
        raise HTTPException(status_code=403, detail="Cross-institution data access is prohibited.")

    for field in (
        "roll_number",
        "full_name",
        "department",
        "program",
        "specialization",
        "academic_year",
        "enrollment_year",
        "graduation_year",
        "academic_status",
        "cgpa_or_percentage",
        "honors_or_distinctions",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(student, field, val.strip() if isinstance(val, str) else val)
    if payload.email is not None:
        student.email = payload.email.strip().lower()

    if student.enrollment_year and student.graduation_year and student.graduation_year < student.enrollment_year:
        raise HTTPException(status_code=422, detail="Graduation year cannot be earlier than enrollment year.")

    record_audit_log(
        db,
        action="STUDENT_UPDATED",
        entity_type="student",
        entity_id=student.id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        metadata={"institution_id": str(institution.id), "registration_number": student.registration_number},
        request=request,
    )
    db.commit()
    db.refresh(student)
    return _to_student_read(student)


@router.post("/{student_id}/archive", response_model=StudentRead)
def archive_student(
    student_id: uuid.UUID,
    request: Request,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> StudentRead:
    student = db.get(Student, student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student record not found.")
    if student.institution_id != institution.id:
        raise HTTPException(status_code=403, detail="Cross-institution data access is prohibited.")

    student.is_archived = True
    student.academic_status = StudentAcademicStatus.ARCHIVED
    record_audit_log(
        db,
        action="STUDENT_ARCHIVED",
        entity_type="student",
        entity_id=student.id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        metadata={"institution_id": str(institution.id), "registration_number": student.registration_number},
        request=request,
    )
    db.commit()
    db.refresh(student)
    return _to_student_read(student)


@router.post("/{student_id}/photo", response_model=StudentRead)
async def upload_student_photo(
    student_id: uuid.UUID,
    file: UploadFile = File(...),
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> StudentRead:
    student = db.get(Student, student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student record not found.")
    if student.institution_id != institution.id:
        raise HTTPException(status_code=403, detail="Cross-institution data access is prohibited.")

    rel_path = await save_image_asset(
        sub_folder=Path("students") / str(institution.id),
        upload=file,
        db=db,
        entity_type="student_photo",
        institution_id=institution.id,
        uploaded_by_user_id=current_user.id,
    )
    student.photo_storage_path = rel_path
    db.commit()
    db.refresh(student)
    return _to_student_read(student)


@router.get("/{student_id}/photo")
def get_student_photo(
    student_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    student = db.get(Student, student_id)
    if not student or not student.photo_storage_path:
        raise HTTPException(status_code=404, detail="Student photograph not found.")

    if current_user.role == UserRole.INSTITUTION:
        institution = get_current_institution(current_user=current_user, db=db)
        if student.institution_id != institution.id:
            raise HTTPException(status_code=403, detail="Cross-institution data access is prohibited.")
    elif current_user.role == UserRole.STUDENT:
        if student.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="Access denied.")
    else:
        raise HTTPException(status_code=403, detail="Access denied.")

    file_path = resolve_stored_document_path(student.photo_storage_path)
    return FileResponse(path=file_path)


@router.post("/{student_id}/send-link-invite", response_model=StudentLinkInviteResponse)
def send_student_link_invite(
    student_id: uuid.UUID,
    request: Request,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> StudentLinkInviteResponse:
    student = db.get(Student, student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student record not found.")
    if student.institution_id != institution.id:
        raise HTTPException(status_code=403, detail="Cross-institution data access is prohibited.")

    raw_token = secrets.token_urlsafe(24)
    student.link_token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    student.link_status = StudentLinkStatus.INVITED
    student.link_invited_at = datetime.now(timezone.utc)

    matched_user = db.scalar(
        select(User).where(User.email == student.email.lower(), User.role == UserRole.STUDENT)
    )
    if matched_user:
        create_notification(
            db,
            user_id=matched_user.id,
            institution_id=institution.id,
            notification_type=NotificationType.STUDENT_ACCOUNT_INVITATION,
            title="Student Account Linking Invitation",
            message=(
                f"{institution.name} invited you to link your student profile "
                f"({student.registration_number}). Use the verification token in your Student Portal."
            ),
        )

    record_audit_log(
        db,
        action="STUDENT_LINK_INVITE_SENT",
        entity_type="student",
        entity_id=student.id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        metadata={"institution_id": str(institution.id), "registration_number": student.registration_number},
        request=request,
    )
    delivery_entry = queue_email(
        db,
        recipient_email=student.email,
        subject=f"CertiChain Student Account Linking Invitation — {institution.name}",
        template_name="student_account_invitation",
        greeting=f"Hello {student.full_name},",
        body_lines=[
            f"{institution.name} has registered your academic profile ({student.registration_number}) on CertiChain.",
            f"Verification token for linking in your Student Portal: {raw_token}",
        ],
        cta_label="Open Student Portal",
        cta_url=f"{settings.FRONTEND_BASE_URL.rstrip('/')}/dashboard/student",
        related_entity_type="student",
        related_entity_id=student.id,
    )

    db.commit()

    return StudentLinkInviteResponse(
        student_id=student.id,
        link_status=student.link_status,
        verification_token=raw_token,
        delivery_status=delivery_entry.status,
    )


@router.get("/{student_id}", response_model=StudentRead)
def get_student(
    student_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StudentRead:
    student = db.get(Student, student_id)
    if not student:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student record not found.")

    if current_user.role == UserRole.INSTITUTION:
        institution = get_current_institution(current_user=current_user, db=db)
        if student.institution_id != institution.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cross-institution data access is prohibited.",
            )
        return _to_student_read(student)

    if current_user.role == UserRole.STUDENT and student.user_id == current_user.id:
        return _to_student_read(student)

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have permission to view this student record.",
    )

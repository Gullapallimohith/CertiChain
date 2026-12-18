from datetime import date
from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_institution, require_roles
from app.database.session import get_db
from app.models.enums import CertificateType, UserRole
from app.models.institution import Institution
from app.models.user import User
from app.services.analytics_reporting_service import (
    generate_admin_report_export,
    generate_institution_report_export,
    get_admin_platform_analytics,
    get_employer_analytics,
    get_institution_analytics,
)

router = APIRouter(prefix="/analytics", tags=["Analytics & Reporting"])


@router.get("/institution")
def institution_analytics_dashboard(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    certificate_type: CertificateType | None = Query(default=None),
    department: str | None = Query(default=None),
    institution: Institution = Depends(get_current_institution),
    _: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> dict:
    return get_institution_analytics(
        db,
        institution=institution,
        date_from=date_from,
        date_to=date_to,
        certificate_type=certificate_type,
        department=department,
    )


@router.get("/admin")
def admin_platform_analytics_dashboard(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    certificate_type: CertificateType | None = Query(default=None),
    network_name: str | None = Query(default=None),
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> dict:
    return get_admin_platform_analytics(
        db,
        date_from=date_from,
        date_to=date_to,
        certificate_type=certificate_type,
        network_name=network_name,
    )


@router.get("/employer")
def employer_verification_analytics(
    current_user: User = Depends(require_roles(UserRole.EMPLOYER, UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> dict:
    return get_employer_analytics(db, employer_user=current_user)


@router.get("/reports/institution/{report_type}")
def export_institution_report(
    report_type: str,
    request: Request,
    fmt: str = Query(default="csv"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> Response:
    content, media_type, filename = generate_institution_report_export(
        db,
        institution=institution,
        actor_user=current_user,
        report_type=report_type,
        fmt=fmt,
        date_from=date_from,
        date_to=date_to,
        request=request,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/reports/admin/{report_type}")
def export_admin_report(
    report_type: str,
    request: Request,
    fmt: str = Query(default="csv"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    admin_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> Response:
    content, media_type, filename = generate_admin_report_export(
        db,
        admin_user=admin_user,
        report_type=report_type,
        fmt=fmt,
        date_from=date_from,
        date_to=date_to,
        request=request,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

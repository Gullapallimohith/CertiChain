from collections import defaultdict
import csv
from datetime import date, datetime, time, timezone
import io
from fastapi import HTTPException, Request
from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.batch import CertificateIssuanceBatch
from app.models.blockchain import BlockchainReconciliationRecord, BlockchainTransaction, VerificationHistory
from app.models.certificate import Certificate
from app.models.enums import (
    BlockchainTransactionStatus,
    CertificateStatus,
    CertificateType,
    InstitutionStatus,
    VerificationRequestStatus,
)
from app.models.institution import Institution
from app.models.revocation import CertificateRevocation
from app.models.student import Student
from app.models.user import User
from app.models.verification_request import CertificateVerificationRequest
from app.services.audit_service import record_audit_log
from app.services.student_import_service import sanitize_csv_cell


def _date_bounds(date_from: date | None, date_to: date | None) -> tuple[datetime | None, datetime | None]:
    start = datetime.combine(date_from, time.min, tzinfo=timezone.utc) if date_from else None
    end = datetime.combine(date_to, time.max, tzinfo=timezone.utc) if date_to else None
    return start, end


def _to_utc_month(dt: datetime | None) -> str:
    if not dt:
        return "Unknown"
    return dt.strftime("%Y-%m")


def get_institution_analytics(
    db: Session,
    *,
    institution: Institution,
    date_from: date | None = None,
    date_to: date | None = None,
    certificate_type: CertificateType | None = None,
    department: str | None = None,
) -> dict:
    start_dt, end_dt = _date_bounds(date_from, date_to)

    total_students = (
        db.scalar(select(func.count(Student.id)).where(Student.institution_id == institution.id)) or 0
    )

    cert_stmt = select(Certificate).where(
        Certificate.institution_id == institution.id,
        Certificate.status != CertificateStatus.DRAFT,
    )
    if start_dt:
        cert_stmt = cert_stmt.where(Certificate.created_at >= start_dt)
    if end_dt:
        cert_stmt = cert_stmt.where(Certificate.created_at <= end_dt)
    if certificate_type:
        cert_stmt = cert_stmt.where(Certificate.certificate_type == certificate_type)
    if department and department.strip():
        cert_stmt = cert_stmt.where(Certificate.department.ilike(department.strip()))

    certs = list(db.scalars(cert_stmt.order_by(Certificate.created_at.asc())))

    total_generated = len(certs)
    bc_registered = sum(1 for c in certs if c.status == CertificateStatus.BLOCKCHAIN_REGISTERED or c.on_chain_anchored)
    pending_bc = sum(1 for c in certs if c.status == CertificateStatus.PENDING_BLOCKCHAIN_REGISTRATION)
    revoked_cnt = sum(1 for c in certs if c.status == CertificateStatus.REVOKED)
    replacement_cnt = sum(1 for c in certs if c.version > 1 or c.replaced_certificate_id is not None)

    legacy_stmt = select(CertificateVerificationRequest).where(
        CertificateVerificationRequest.target_institution_id == institution.id
    )
    if start_dt:
        legacy_stmt = legacy_stmt.where(CertificateVerificationRequest.created_at >= start_dt)
    if end_dt:
        legacy_stmt = legacy_stmt.where(CertificateVerificationRequest.created_at <= end_dt)
    legacy_rows = list(db.scalars(legacy_stmt))

    legacy_total = len(legacy_rows)
    legacy_approved = sum(
        1
        for r in legacy_rows
        if r.status
        in (
            VerificationRequestStatus.INSTITUTION_VERIFIED,
            VerificationRequestStatus.BLOCKCHAIN_PENDING,
            VerificationRequestStatus.BLOCKCHAIN_REGISTERED,
        )
    )
    legacy_pending = sum(
        1
        for r in legacy_rows
        if r.status
        in (
            VerificationRequestStatus.SUBMITTED,
            VerificationRequestStatus.UNDER_REVIEW,
            VerificationRequestStatus.ADDITIONAL_INFORMATION_REQUIRED,
        )
    )
    legacy_decided = legacy_approved + sum(1 for r in legacy_rows if r.status == VerificationRequestStatus.REJECTED)
    legacy_approval_rate = round((legacy_approved / legacy_decided) * 100.0, 1) if legacy_decided > 0 else 0.0

    batch_stmt = select(CertificateIssuanceBatch).where(CertificateIssuanceBatch.institution_id == institution.id)
    if start_dt:
        batch_stmt = batch_stmt.where(CertificateIssuanceBatch.created_at >= start_dt)
    if end_dt:
        batch_stmt = batch_stmt.where(CertificateIssuanceBatch.created_at <= end_dt)
    batches = list(db.scalars(batch_stmt.order_by(CertificateIssuanceBatch.created_at.desc())))

    bulk_items_total = sum(b.total_records for b in batches)
    bulk_items_success = sum(b.successful_records for b in batches)
    bulk_success_rate = round((bulk_items_success / bulk_items_total) * 100.0, 1) if bulk_items_total > 0 else 0.0

    tx_stmt = select(BlockchainTransaction).where(BlockchainTransaction.institution_id == institution.id)
    if start_dt:
        tx_stmt = tx_stmt.where(BlockchainTransaction.created_at >= start_dt)
    if end_dt:
        tx_stmt = tx_stmt.where(BlockchainTransaction.created_at <= end_dt)
    txs = list(db.scalars(tx_stmt))
    failed_txs = sum(1 for t in txs if t.status == BlockchainTransactionStatus.FAILED)

    inst_cert_ids = [c.id for c in certs]
    ver_count = 0
    if inst_cert_ids:
        ver_count = (
            db.scalar(
                select(func.count(VerificationHistory.id)).where(
                    VerificationHistory.certificate_id.in_(inst_cert_ids)
                )
            )
            or 0
        )

    monthly_map: dict[str, dict[str, int]] = defaultdict(lambda: {"generated": 0, "blockchain_registered": 0, "revoked": 0})
    dept_map: dict[str, int] = defaultdict(int)
    type_map: dict[str, int] = defaultdict(int)
    year_map: dict[int, int] = defaultdict(int)

    for c in certs:
        m = _to_utc_month(c.generated_at or c.created_at)
        monthly_map[m]["generated"] += 1
        if c.on_chain_anchored:
            monthly_map[m]["blockchain_registered"] += 1
        if c.status == CertificateStatus.REVOKED:
            rm = _to_utc_month(c.revoked_at or c.updated_at)
            monthly_map[rm]["revoked"] += 1
        dept_map[c.department or "General"] += 1
        type_map[c.certificate_type.value] += 1
        year_map[c.graduation_year] += 1

    tx_monthly: dict[str, dict[str, int]] = defaultdict(lambda: {"confirmed": 0, "failed": 0})
    for t in txs:
        tm = _to_utc_month(t.created_at)
        if t.status == BlockchainTransactionStatus.CONFIRMED:
            tx_monthly[tm]["confirmed"] += 1
        elif t.status == BlockchainTransactionStatus.FAILED:
            tx_monthly[tm]["failed"] += 1

    legacy_status_map: dict[str, int] = defaultdict(int)
    for r in legacy_rows:
        legacy_status_map[r.status.value] += 1

    return {
        "kpis": {
            "total_students": total_students,
            "total_generated_certificates": total_generated,
            "blockchain_registered_certificates": bc_registered,
            "pending_blockchain_certificates": pending_bc,
            "revoked_certificates": revoked_cnt,
            "replacement_certificates": replacement_cnt,
            "legacy_requests_total": legacy_total,
            "legacy_approved_total": legacy_approved,
            "legacy_pending_total": legacy_pending,
            "legacy_approval_rate_pct": legacy_approval_rate,
            "bulk_batches_total": len(batches),
            "bulk_success_rate_pct": bulk_success_rate,
            "failed_blockchain_transactions": failed_txs,
            "verification_activity": ver_count,
        },
        "charts": {
            "monthly_issuance": [
                {"month": k, **monthly_map[k]} for k in sorted(monthly_map.keys())
            ],
            "by_department": [
                {"department": k, "count": v} for k, v in sorted(dept_map.items(), key=lambda x: -x[1])
            ],
            "by_certificate_type": [
                {"certificate_type": k, "count": v} for k, v in sorted(type_map.items(), key=lambda x: -x[1])
            ],
            "by_graduation_year": [
                {"year": str(k), "count": year_map[k]} for k in sorted(year_map.keys())
            ],
            "blockchain_trends": [
                {"month": k, **tx_monthly[k]} for k in sorted(tx_monthly.keys())
            ],
            "legacy_status_breakdown": [
                {"status": k, "count": v} for k, v in legacy_status_map.items()
            ],
            "revocation_trends": [
                {"month": k, "revoked": monthly_map[k]["revoked"]}
                for k in sorted(monthly_map.keys())
                if monthly_map[k]["revoked"] > 0
            ],
            "batch_performance": [
                {
                    "batch_code": b.batch_code,
                    "successful": b.successful_records,
                    "failed": b.failed_records,
                    "skipped": b.skipped_records,
                }
                for b in batches[:10]
            ],
        },
    }


def get_admin_platform_analytics(
    db: Session,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    certificate_type: CertificateType | None = None,
    network_name: str | None = None,
) -> dict:
    start_dt, end_dt = _date_bounds(date_from, date_to)
    institutions = list(db.scalars(select(Institution).order_by(Institution.name.asc())))

    total_inst = len(institutions)
    approved_inst = sum(1 for i in institutions if i.status == InstitutionStatus.APPROVED)
    suspended_inst = sum(1 for i in institutions if i.status == InstitutionStatus.SUSPENDED)
    total_students = db.scalar(select(func.count(Student.id))) or 0

    cert_stmt = select(Certificate).where(Certificate.status != CertificateStatus.DRAFT)
    if start_dt:
        cert_stmt = cert_stmt.where(Certificate.created_at >= start_dt)
    if end_dt:
        cert_stmt = cert_stmt.where(Certificate.created_at <= end_dt)
    if certificate_type:
        cert_stmt = cert_stmt.where(Certificate.certificate_type == certificate_type)
    if network_name and network_name.strip():
        cert_stmt = cert_stmt.where(Certificate.blockchain_network == network_name.strip())
    certs = list(db.scalars(cert_stmt))

    tx_stmt = select(BlockchainTransaction)
    if start_dt:
        tx_stmt = tx_stmt.where(BlockchainTransaction.created_at >= start_dt)
    if end_dt:
        tx_stmt = tx_stmt.where(BlockchainTransaction.created_at <= end_dt)
    if network_name and network_name.strip():
        tx_stmt = tx_stmt.where(BlockchainTransaction.network_name == network_name.strip())
    txs = list(db.scalars(tx_stmt))

    confirmed_txs = sum(1 for t in txs if t.status == BlockchainTransactionStatus.CONFIRMED)
    failed_txs = sum(1 for t in txs if t.status == BlockchainTransactionStatus.FAILED)
    decided_txs = confirmed_txs + failed_txs
    tx_success_rate = round((confirmed_txs / decided_txs) * 100.0, 1) if decided_txs > 0 else 0.0

    legacy_total = db.scalar(select(func.count(CertificateVerificationRequest.id))) or 0
    batches = list(db.scalars(select(CertificateIssuanceBatch).order_by(CertificateIssuanceBatch.created_at.desc())))
    open_recon = (
        db.scalar(
            select(func.count(BlockchainReconciliationRecord.id)).where(
                BlockchainReconciliationRecord.status == "OPEN"
            )
        )
        or 0
    )

    inst_comp = []
    for inst in institutions:
        i_certs = [c for c in certs if c.institution_id == inst.id]
        i_students = db.scalar(select(func.count(Student.id)).where(Student.institution_id == inst.id)) or 0
        i_legacy = (
            db.scalar(
                select(func.count(CertificateVerificationRequest.id)).where(
                    CertificateVerificationRequest.target_institution_id == inst.id
                )
            )
            or 0
        )
        i_batches = sum(1 for b in batches if b.institution_id == inst.id)
        inst_comp.append(
            {
                "institution_id": str(inst.id),
                "institution_name": inst.name,
                "status": inst.status.value,
                "students": i_students,
                "generated_certificates": len(i_certs),
                "blockchain_registered": sum(1 for c in i_certs if c.on_chain_anchored),
                "revoked": sum(1 for c in i_certs if c.status == CertificateStatus.REVOKED),
                "legacy_requests": i_legacy,
                "bulk_batches": i_batches,
            }
        )

    monthly_map: dict[str, dict[str, int]] = defaultdict(lambda: {"generated": 0, "blockchain_registered": 0, "revoked": 0})
    type_map: dict[str, int] = defaultdict(int)
    for c in certs:
        m = _to_utc_month(c.generated_at or c.created_at)
        monthly_map[m]["generated"] += 1
        if c.on_chain_anchored:
            monthly_map[m]["blockchain_registered"] += 1
        if c.status == CertificateStatus.REVOKED:
            monthly_map[_to_utc_month(c.revoked_at or c.updated_at)]["revoked"] += 1
        type_map[c.certificate_type.value] += 1

    suspicious_legacy = list(
        db.scalars(
            select(CertificateVerificationRequest)
            .where(CertificateVerificationRequest.suspicious_flag.is_(True))
            .order_by(CertificateVerificationRequest.created_at.desc())
            .limit(10)
        )
    )
    recent_revs = list(
        db.scalars(select(CertificateRevocation).order_by(CertificateRevocation.created_at.desc()).limit(10))
    )

    return {
        "kpis": {
            "total_institutions": total_inst,
            "approved_institutions": approved_inst,
            "suspended_institutions": suspended_inst,
            "total_students": total_students,
            "total_generated_certificates": len(certs),
            "total_blockchain_registered": sum(1 for c in certs if c.on_chain_anchored),
            "total_legacy_requests": legacy_total,
            "total_revoked_certificates": sum(1 for c in certs if c.status == CertificateStatus.REVOKED),
            "total_replacement_certificates": sum(1 for c in certs if c.version > 1 or c.replaced_certificate_id is not None),
            "total_bulk_batches": len(batches),
            "blockchain_tx_success_rate_pct": tx_success_rate,
            "failed_transactions": failed_txs,
            "reconciliation_required_records": open_recon,
        },
        "charts": {
            "monthly_issuance": [{"month": k, **monthly_map[k]} for k in sorted(monthly_map.keys())],
            "by_certificate_type": [{"certificate_type": k, "count": v} for k, v in type_map.items()],
        },
        "institution_comparisons": inst_comp,
        "recent_batches": [
            {
                "id": str(b.id),
                "batch_code": b.batch_code,
                "institution_id": str(b.institution_id),
                "status": b.status.value,
                "total_records": b.total_records,
                "successful_records": b.successful_records,
                "failed_records": b.failed_records,
                "created_at": b.created_at.isoformat(),
            }
            for b in batches[:10]
        ],
        "recent_revocations": [
            {
                "id": str(r.id),
                "request_code": r.request_code,
                "certificate_id": str(r.certificate_id),
                "reason_code": r.reason_code,
                "request_status": r.request_status.value,
                "is_emergency_admin_action": r.is_emergency_admin_action,
                "created_at": r.created_at.isoformat(),
            }
            for r in recent_revs
        ],
        "suspicious_alerts": [
            {
                "request_code": s.request_code,
                "reason": s.suspicious_reason,
                "status": s.status.value,
                "created_at": s.created_at.isoformat(),
            }
            for s in suspicious_legacy
        ],
    }


def get_employer_analytics(db: Session, *, employer_user: User) -> dict:
    rows = list(
        db.scalars(
            select(VerificationHistory)
            .where(VerificationHistory.verifier_user_id == employer_user.id)
            .order_by(VerificationHistory.created_at.desc())
        )
    )
    status_counts: dict[str, int] = defaultdict(int)
    for r in rows:
        status_counts[r.result_status] += 1

    return {
        "kpis": {
            "total_verification_attempts": len(rows),
            "document_integrity_verified": status_counts["DOCUMENT_INTEGRITY_VERIFIED"],
            "blockchain_registration_confirmed": status_counts["BLOCKCHAIN_REGISTRATION_CONFIRMED"],
            "hash_mismatches": status_counts["DOCUMENT_HASH_MISMATCH"],
            "revoked_results": status_counts["CERTIFICATE_REVOKED"],
            "pending_results": (
                status_counts["BLOCKCHAIN_REGISTRATION_PENDING"]
                + status_counts["INSTITUTION_VERIFIED_PENDING_BLOCKCHAIN"]
                + status_counts["LEGACY_VERIFICATION_PENDING"]
            ),
        },
        "by_status": [{"status": k, "count": v} for k, v in status_counts.items()],
        "recent_activity": [
            {
                "id": str(r.id),
                "certificate_code": r.certificate_code,
                "masked_student_name": r.masked_student_name,
                "institution_name": r.institution_name,
                "verification_method": r.verification_method,
                "result_status": r.result_status,
                "tx_hash": r.tx_hash,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows[:25]
        ],
    }


def _rows_to_bytes(title: str, headers: list[str], rows: list[list[object]], fmt: str) -> tuple[bytes, str, str]:
    clean_rows = [[sanitize_csv_cell(cell) for cell in row] for row in rows]

    if fmt == "csv":
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow([sanitize_csv_cell(h) for h in headers])
        writer.writerows(clean_rows)
        return out.getvalue().encode("utf-8"), "text/csv", "csv"

    if fmt == "xlsx":
        wb = Workbook()
        ws = wb.active
        ws.title = title[:30]
        ws.append([sanitize_csv_cell(h) for h in headers])
        for row in clean_rows:
            ws.append(row)
        out = io.BytesIO()
        wb.save(out)
        return (
            out.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "xlsx",
        )

    if fmt == "pdf":
        buf = io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=landscape(A4), topMargin=28, bottomMargin=28, leftMargin=24, rightMargin=24)
        styles = getSampleStyleSheet()
        elements = [
            Paragraph(f"<b>CertiChain Official Report — {title}</b>", styles["Heading2"]),
            Paragraph(f"Generated UTC: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}", styles["Normal"]),
            Spacer(1, 12),
        ]
        table_data = [[str(h) for h in headers]] + [[str(c)[:38] for c in r] for r in clean_rows[:250]]
        t = Table(table_data, repeatRows=1)
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#312E81")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ]
            )
        )
        elements.append(t)
        doc.build(elements)
        return buf.getvalue(), "application/pdf", "pdf"

    raise HTTPException(status_code=400, detail="Format must be csv, xlsx, or pdf.")


def generate_institution_report_export(
    db: Session,
    *,
    institution: Institution,
    actor_user: User,
    report_type: str,
    fmt: str,
    date_from: date | None = None,
    date_to: date | None = None,
    request: Request | None = None,
) -> tuple[bytes, str, str]:
    start_dt, end_dt = _date_bounds(date_from, date_to)
    rt = report_type.strip().lower()
    headers: list[str] = []
    rows: list[list[object]] = []

    if rt == "students":
        headers = ["Registration No", "Full Name", "Email", "Department", "Program", "Graduation Year", "Status", "Link Status"]
        for s in db.scalars(select(Student).where(Student.institution_id == institution.id).order_by(Student.registration_number.asc())):
            rows.append([s.registration_number, s.full_name, s.email, s.department, s.program, s.graduation_year, s.academic_status.value, s.link_status.value])
    elif rt == "certificates":
        headers = ["Certificate Code", "Student Reg No", "Type", "Program", "Year", "Status", "SHA-256", "Tx Hash"]
        stmt = select(Certificate).where(Certificate.institution_id == institution.id, Certificate.status != CertificateStatus.DRAFT)
        if start_dt:
            stmt = stmt.where(Certificate.created_at >= start_dt)
        if end_dt:
            stmt = stmt.where(Certificate.created_at <= end_dt)
        for c in db.scalars(stmt.order_by(Certificate.created_at.desc())):
            stu = db.get(Student, c.student_id)
            rows.append([c.certificate_code, stu.registration_number if stu else "", c.certificate_type.value, c.degree_or_course, c.graduation_year, c.status.value, c.document_hash_sha256, c.blockchain_tx_hash or ""])
    elif rt == "bulk_batches":
        headers = ["Batch Code", "Source", "Status", "Total", "Succeeded", "Failed", "Skipped", "Created At"]
        for b in db.scalars(select(CertificateIssuanceBatch).where(CertificateIssuanceBatch.institution_id == institution.id).order_by(CertificateIssuanceBatch.created_at.desc())):
            rows.append([b.batch_code, b.source_type, b.status.value, b.total_records, b.successful_records, b.failed_records, b.skipped_records, b.created_at.isoformat()])
    elif rt == "blockchain_transactions":
        headers = ["Tx Hash", "Type", "Status", "Sender", "Block #", "Gas Used", "Chain ID", "Submitted At"]
        for t in db.scalars(select(BlockchainTransaction).where(BlockchainTransaction.institution_id == institution.id).order_by(BlockchainTransaction.created_at.desc())):
            rows.append([t.tx_hash or "", t.transaction_type.value, t.status.value, t.sender_wallet, t.block_number or "", t.gas_used or "", t.chain_id, t.submitted_at.isoformat() if t.submitted_at else ""])
    elif rt == "revocations":
        headers = ["Request Code", "Certificate ID", "Reason Category", "Status", "Admin Review Req", "Tx Hash", "Revoked At"]
        for r in db.scalars(select(CertificateRevocation).where(CertificateRevocation.institution_id == institution.id).order_by(CertificateRevocation.created_at.desc())):
            rows.append([r.request_code or str(r.id), str(r.certificate_id), r.reason_code, r.request_status.value, r.requires_admin_approval, r.blockchain_tx_hash or "", r.revoked_at.isoformat() if r.revoked_at else ""])
    elif rt == "legacy_verifications":
        headers = ["Request Code", "Student Name", "Reg No", "Orig Cert No", "Degree", "Year", "Status", "Tx Hash"]
        for leg in db.scalars(select(CertificateVerificationRequest).where(CertificateVerificationRequest.target_institution_id == institution.id).order_by(CertificateVerificationRequest.created_at.desc())):
            rows.append([leg.request_code, leg.claimed_student_name, leg.claimed_registration_number, leg.original_certificate_number or "", leg.claimed_degree_or_course, leg.claimed_graduation_year, leg.status.value, leg.blockchain_tx_hash or ""])
    elif rt == "monthly_analytics":
        analytics = get_institution_analytics(db, institution=institution, date_from=date_from, date_to=date_to)
        headers = ["Month", "Generated Certificates", "Blockchain Registered", "Revoked"]
        for m in analytics["charts"]["monthly_issuance"]:
            rows.append([m["month"], m["generated"], m["blockchain_registered"], m["revoked"]])
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported institution report type '{report_type}'.")

    content, media_type, ext = _rows_to_bytes(f"{institution.institution_code}_{rt}", headers, rows, fmt.lower())
    record_audit_log(
        db,
        action="INSTITUTION_REPORT_EXPORTED",
        entity_type="institution_report",
        entity_id=institution.id,
        actor_user_id=actor_user.id,
        actor_role=actor_user.role.value,
        metadata={"report_type": rt, "format": ext, "row_count": len(rows)},
        request=request,
    )
    db.commit()
    return content, media_type, f"{institution.institution_code}_{rt}.{ext}"


def generate_admin_report_export(
    db: Session,
    *,
    admin_user: User,
    report_type: str,
    fmt: str,
    date_from: date | None = None,
    date_to: date | None = None,
    request: Request | None = None,
) -> tuple[bytes, str, str]:
    rt = report_type.strip().lower()
    headers: list[str] = []
    rows: list[list[object]] = []

    if rt == "institutions":
        headers = ["Institution Name", "Code", "Type", "Status", "Can Issue", "Wallet Verified", "Blockchain Auth"]
        for i in db.scalars(select(Institution).order_by(Institution.name.asc())):
            rows.append([i.name, i.institution_code, i.institution_type, i.status.value, i.can_issue_certificates, i.wallet_verified, i.blockchain_authorized])
    elif rt == "platform_certificates":
        data = get_admin_platform_analytics(db, date_from=date_from, date_to=date_to)
        headers = ["Institution", "Status", "Students", "Generated", "On-Chain", "Revoked", "Legacy", "Batches"]
        for r in data["institution_comparisons"]:
            rows.append([r["institution_name"], r["status"], r["students"], r["generated_certificates"], r["blockchain_registered"], r["revoked"], r["legacy_requests"], r["bulk_batches"]])
    elif rt == "blockchain_transactions":
        headers = ["Tx Hash", "Type", "Status", "Sender Wallet", "Block #", "Chain ID", "Submitted At"]
        for t in db.scalars(select(BlockchainTransaction).order_by(BlockchainTransaction.created_at.desc()).limit(500)):
            rows.append([t.tx_hash or "", t.transaction_type.value, t.status.value, t.sender_wallet, t.block_number or "", t.chain_id, t.submitted_at.isoformat() if t.submitted_at else ""])
    elif rt == "revocation_governance":
        headers = ["Request Code", "Certificate ID", "Institution ID", "Reason Category", "Status", "Emergency Admin", "Tx Hash"]
        for r in db.scalars(select(CertificateRevocation).order_by(CertificateRevocation.created_at.desc()).limit(500)):
            rows.append([r.request_code or str(r.id), str(r.certificate_id), str(r.institution_id or ""), r.reason_code, r.request_status.value, r.is_emergency_admin_action, r.blockchain_tx_hash or ""])
    elif rt == "legacy_verifications":
        headers = ["Request Code", "Target Inst ID", "Orig Cert No", "Degree", "Year", "Status", "Suspicious Flag"]
        for leg in db.scalars(select(CertificateVerificationRequest).order_by(CertificateVerificationRequest.created_at.desc()).limit(500)):
            rows.append([leg.request_code, str(leg.target_institution_id), leg.original_certificate_number or "", leg.claimed_degree_or_course, leg.claimed_graduation_year, leg.status.value, leg.suspicious_flag])
    elif rt == "audit_summary":
        headers = ["Action", "Entity Type", "Actor Role", "Timestamp"]
        for a in db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(500)):
            rows.append([a.action, a.entity_type, a.actor_role or "ANONYMOUS", a.created_at.isoformat()])
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported admin report type '{report_type}'.")

    content, media_type, ext = _rows_to_bytes(f"Platform_{rt}", headers, rows, fmt.lower())
    record_audit_log(
        db,
        action="ADMIN_REPORT_EXPORTED",
        entity_type="platform_report",
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.value,
        metadata={"report_type": rt, "format": ext, "row_count": len(rows)},
        request=request,
    )
    db.commit()
    return content, media_type, f"certichain_platform_{rt}.{ext}"

from datetime import date, datetime
import uuid
from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import CertificateType, VerificationRequestStatus


class LegacyDocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    verification_request_id: uuid.UUID
    document_category: str
    original_filename: str
    mime_type: str
    file_size_bytes: int
    file_hash_sha256: str
    notes: str | None = None
    created_at: datetime


class LegacyAuditLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    verification_request_id: uuid.UUID
    actor_user_id: uuid.UUID | None = None
    actor_name: str | None = None
    actor_role: str | None = None
    action: str
    previous_status: str | None = None
    new_status: str
    remarks: str | None = None
    created_at: datetime


class LegacyInstitutionComparisonRead(BaseModel):
    student_record_found: bool = False
    matched_student_id: uuid.UUID | None = None
    matched_full_name: str | None = None
    matched_program: str | None = None
    matched_department: str | None = None
    matched_graduation_year: int | None = None
    name_matches: bool | None = None
    graduation_year_matches: bool | None = None


class LegacyReportVersionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    version_number: int
    report_hash_sha256: str
    verification_status_snapshot: str
    blockchain_tx_hash: str | None = None
    created_at: datetime


class LegacyRequestDetailRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    request_code: str
    student_user_id: uuid.UUID
    target_institution_id: uuid.UUID
    target_institution_name: str | None = None
    claimed_registration_number: str
    claimed_student_name: str
    claimed_institution_name: str
    claimed_degree_or_course: str
    claimed_department: str
    claimed_graduation_year: int
    claimed_issue_date: date | None = None
    original_certificate_number: str | None = None
    certificate_type: CertificateType
    uploaded_pdf_filename: str | None = None
    uploaded_pdf_size_bytes: int | None = None
    uploaded_pdf_hash_sha256: str
    status: VerificationRequestStatus
    reviewed_by_user_id: uuid.UUID | None = None
    reviewed_at: datetime | None = None
    decision_notes: str | None = None
    rejection_reason: str | None = None
    additional_info_request_note: str | None = None
    resulting_certificate_id: uuid.UUID | None = None
    has_verification_report: bool = False
    qr_available: bool = False
    verification_url: str | None = None
    blockchain_tx_hash: str | None = None
    blockchain_block_number: int | None = None
    blockchain_registered_at: datetime | None = None
    suspicious_flag: bool = False
    suspicious_reason: str | None = None
    documents: list[LegacyDocumentRead] = []
    audit_logs: list[LegacyAuditLogRead] = []
    report_versions: list[LegacyReportVersionRead] = []
    institutional_comparison: LegacyInstitutionComparisonRead | None = None
    created_at: datetime
    updated_at: datetime


class LegacyRequestListResponse(BaseModel):
    items: list[LegacyRequestDetailRead]
    total: int
    page: int
    page_size: int
    counts: dict[str, int]


class LegacyReviewDecisionRequest(BaseModel):
    remarks: str | None = Field(default=None, max_length=1000)


class LegacyReasonRequiredRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=1000)


class LegacyAdminMonitorResponse(BaseModel):
    total_submissions: int
    pending_reviews: int
    under_review: int
    additional_info_required: int
    institution_verified: int
    rejected: int
    blockchain_pending: int
    blockchain_registered: int
    revoked: int
    failed_transactions: int
    suspicious_count: int
    institution_breakdown: list[dict]
    suspicious_requests: list[LegacyRequestDetailRead]
    recent_audit_logs: list[LegacyAuditLogRead]

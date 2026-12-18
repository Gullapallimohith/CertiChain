from datetime import date, datetime
import uuid
from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import BatchItemStatus, BatchProcessingStatus, CertificateType


class BulkSpreadsheetPreviewRow(BaseModel):
    row_index: int
    registration_number: str = ""
    student_full_name: str = ""
    department: str = ""
    degree_or_course: str = ""
    specialization: str | None = None
    certificate_type: str = "DEGREE"
    certificate_title: str | None = None
    graduation_year: int | None = None
    issue_date: str | None = None
    academic_achievement: str | None = None
    signatory_name: str | None = None
    signatory_designation: str | None = None
    matched_student_id: uuid.UUID | None = None
    matched_student_email: str | None = None
    validation_status: str = "VALID"
    errors: list[str] = []


class BulkSpreadsheetPreviewResponse(BaseModel):
    filename: str
    file_format: str
    detected_columns: list[str]
    total_rows: int
    valid_rows: int
    invalid_rows: int
    duplicate_rows: int
    unmatched_student_rows: int
    rows: list[BulkSpreadsheetPreviewRow]


class BulkSharedConfig(BaseModel):
    certificate_type: CertificateType = CertificateType.DEGREE
    template_id: str = "classic_university"
    orientation: str = Field(default="landscape", pattern="^(landscape|portrait)$")
    accent_color: str = Field(default="#312E81", pattern="^#[0-9A-Fa-f]{6}$")
    certificate_title: str = Field(default="Certificate of Academic Completion", min_length=2, max_length=200)
    degree_or_course_override: str | None = Field(default=None, max_length=200)
    issue_date: date
    signatory_name: str = Field(default="Dr. Academic Registrar", min_length=2, max_length=150)
    signatory_designation: str = Field(default="Registrar & Controller of Examinations", min_length=2, max_length=150)
    achievement_details: str | None = Field(default=None, max_length=500)


class BulkBatchCreateFromDirectoryRequest(BaseModel):
    student_ids: list[uuid.UUID] | None = None
    department: str | None = None
    program: str | None = None
    graduation_year: int | None = None
    academic_year: str | None = None
    config: BulkSharedConfig
    queue_immediately: bool = True


class BulkSpreadsheetConfirmRow(BaseModel):
    row_index: int
    registration_number: str = Field(min_length=1, max_length=100)
    student_full_name: str = Field(min_length=1, max_length=150)
    department: str = Field(min_length=1, max_length=150)
    degree_or_course: str = Field(min_length=1, max_length=200)
    specialization: str | None = None
    certificate_type: CertificateType = CertificateType.DEGREE
    certificate_title: str | None = None
    graduation_year: int = Field(ge=1950, le=2100)
    issue_date: date
    academic_achievement: str | None = None
    signatory_name: str | None = None
    signatory_designation: str | None = None


class BulkBatchConfirmSpreadsheetRequest(BaseModel):
    source_type: str = Field(pattern="^(EXCEL|CSV)$")
    original_filename: str = Field(min_length=1, max_length=255)
    config: BulkSharedConfig
    rows: list[BulkSpreadsheetConfirmRow] = Field(min_length=1)
    create_unmatched_students: bool = False
    unmatched_student_emails: dict[str, str] = {}
    queue_immediately: bool = True


class BulkSamplePreviewRequest(BaseModel):
    student_name: str = "Sample Student Name"
    registration_number: str = "SAMPLE-2026-001"
    degree_or_course: str = "B.Tech Computer Science"
    department: str = "Computer Science"
    graduation_year: int = 2026
    config: BulkSharedConfig


class BatchItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    batch_id: uuid.UUID
    row_index: int
    student_id: uuid.UUID | None = None
    certificate_id: uuid.UUID | None = None
    certificate_code: str | None = None
    certificate_status: str | None = None
    tx_hash: str | None = None
    registration_number: str
    student_full_name: str
    department: str
    degree_or_course: str
    specialization: str | None = None
    certificate_type: CertificateType
    certificate_title: str | None = None
    graduation_year: int
    issue_date: date
    academic_achievement: str | None = None
    signatory_name: str | None = None
    signatory_designation: str | None = None
    validation_status: str
    validation_errors_json: list | None = None
    status: BatchItemStatus
    error_message: str | None = None
    retry_count: int
    created_at: datetime
    updated_at: datetime


class BatchEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    batch_id: uuid.UUID
    batch_item_id: uuid.UUID | None = None
    event_type: str
    message: str
    metadata_json: dict | None = None
    created_at: datetime


class BatchSummaryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    batch_code: str
    institution_id: uuid.UUID
    institution_name: str | None = None
    source_type: str
    original_filename: str | None = None
    certificate_type: CertificateType
    template_id: str
    template_version: str
    orientation: str
    accent_color: str
    status: BatchProcessingStatus
    total_records: int
    successful_records: int
    failed_records: int
    skipped_records: int
    cancelled_records: int
    blockchain_awaiting_signature: int = 0
    blockchain_submitted: int = 0
    blockchain_confirming: int = 0
    blockchain_confirmed: int = 0
    blockchain_failed: int = 0
    blockchain_reconciliation_required: int = 0
    started_at: datetime | None = None
    completed_at: datetime | None = None
    cancelled_at: datetime | None = None
    failure_summary: str | None = None
    has_zip: bool = False
    zip_size_bytes: int | None = None
    created_at: datetime
    updated_at: datetime


class BatchDetailRead(BatchSummaryRead):
    shared_config_json: dict | None = None
    items: list[BatchItemRead] = []
    events: list[BatchEventRead] = []


class BatchListResponse(BaseModel):
    items: list[BatchSummaryRead]
    total: int
    page: int
    page_size: int


class BulkBlockchainCandidateRead(BaseModel):
    certificate_id: uuid.UUID
    certificate_code: str
    student_name: str
    registration_number: str
    on_chain_certificate_id: str | None = None
    document_hash_bytes32: str | None = None
    eligible: bool
    reason: str | None = None
    status: str


class BulkBlockchainPrepareResponse(BaseModel):
    batch_id: uuid.UUID
    batch_code: str
    contract_address: str
    chain_id: int
    network_name: str
    issuer_wallet: str
    confirmations_required_count: int
    estimated_gas_per_tx: int
    abi: list[dict]
    eligible_items: list[BulkBlockchainCandidateRead]
    ineligible_items: list[BulkBlockchainCandidateRead]


class BulkBlockchainTxItemInput(BaseModel):
    certificate_id: uuid.UUID
    tx_hash: str = Field(min_length=66, max_length=66)
    sender_wallet: str = Field(min_length=42, max_length=42)


class BulkBlockchainSubmitRequest(BaseModel):
    transactions: list[BulkBlockchainTxItemInput] = Field(min_length=1)

from datetime import date, datetime
import uuid
from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import CertificateType, VerificationRequestStatus


class CertificateVerificationRequest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "certificate_verification_requests"
    __table_args__ = (
        Index(
            "uq_legacy_active_hash_per_inst",
            "target_institution_id",
            "uploaded_pdf_hash_sha256",
            unique=True,
            postgresql_where=text("status NOT IN ('REJECTED', 'REVOKED')"),
        ),
        Index(
            "uq_legacy_active_orig_num_per_inst",
            "target_institution_id",
            "original_certificate_number",
            unique=True,
            postgresql_where=text("original_certificate_number IS NOT NULL AND status NOT IN ('REJECTED', 'REVOKED')"),
        ),
    )

    request_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    student_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    target_institution_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("institutions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    claimed_registration_number: Mapped[str] = mapped_column(String(100), nullable=False)
    claimed_student_name: Mapped[str] = mapped_column(String(150), nullable=False)
    claimed_institution_name: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    claimed_degree_or_course: Mapped[str] = mapped_column(String(200), nullable=False)
    claimed_department: Mapped[str] = mapped_column(String(150), nullable=False)
    claimed_graduation_year: Mapped[int] = mapped_column(Integer, nullable=False)
    claimed_issue_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    original_certificate_number: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)

    certificate_type: Mapped[CertificateType] = mapped_column(
        Enum(CertificateType, native_enum=False, length=32),
        nullable=False,
    )
    uploaded_pdf_path: Mapped[str] = mapped_column(String(512), nullable=False)
    uploaded_pdf_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    uploaded_pdf_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    uploaded_pdf_hash_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    extracted_metadata_json: Mapped[dict | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )

    status: Mapped[VerificationRequestStatus] = mapped_column(
        Enum(VerificationRequestStatus, native_enum=False, length=40),
        default=VerificationRequestStatus.SUBMITTED,
        nullable=False,
        index=True,
    )
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    additional_info_request_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    resulting_certificate_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("certificates.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    verification_report_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    qr_storage_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    verification_url: Mapped[str | None] = mapped_column(String(512), nullable=True)

    blockchain_tx_hash: Mapped[str | None] = mapped_column(String(66), nullable=True, index=True)
    blockchain_block_number: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    blockchain_registered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    suspicious_flag: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    suspicious_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)

    documents: Mapped[list["LegacyVerificationDocument"]] = relationship(
        "LegacyVerificationDocument",
        back_populates="verification_request",
        cascade="all, delete-orphan",
        order_by="LegacyVerificationDocument.created_at.asc()",
    )
    audit_logs: Mapped[list["LegacyVerificationAuditLog"]] = relationship(
        "LegacyVerificationAuditLog",
        back_populates="verification_request",
        cascade="all, delete-orphan",
        order_by="LegacyVerificationAuditLog.created_at.asc()",
    )
    report_versions: Mapped[list["LegacyVerificationReportVersion"]] = relationship(
        "LegacyVerificationReportVersion",
        back_populates="verification_request",
        cascade="all, delete-orphan",
        order_by="LegacyVerificationReportVersion.version_number.asc()",
    )


class LegacyVerificationDocument(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "legacy_verification_documents"

    verification_request_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("certificate_verification_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    uploaded_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    document_category: Mapped[str] = mapped_column(String(48), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    file_hash_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    verification_request: Mapped["CertificateVerificationRequest"] = relationship(
        "CertificateVerificationRequest",
        back_populates="documents",
    )


class LegacyVerificationAuditLog(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "legacy_verification_audit_logs"

    verification_request_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("certificate_verification_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    actor_role: Mapped[str | None] = mapped_column(String(32), nullable=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    previous_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    new_status: Mapped[str] = mapped_column(String(40), nullable=False)
    remarks: Mapped[str | None] = mapped_column(Text, nullable=True)

    verification_request: Mapped["CertificateVerificationRequest"] = relationship(
        "CertificateVerificationRequest",
        back_populates="audit_logs",
    )


class LegacyVerificationReportVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "legacy_verification_report_versions"

    verification_request_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("certificate_verification_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    report_hash_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    verification_status_snapshot: Mapped[str] = mapped_column(String(80), nullable=False)
    blockchain_tx_hash: Mapped[str | None] = mapped_column(String(66), nullable=True)

    verification_request: Mapped["CertificateVerificationRequest"] = relationship(
        "CertificateVerificationRequest",
        back_populates="report_versions",
    )

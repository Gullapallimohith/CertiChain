from datetime import date, datetime
import uuid
from sqlalchemy import JSON, Date, DateTime, Enum, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import CertificateType, VerificationRequestStatus


class CertificateVerificationRequest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "certificate_verification_requests"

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
    claimed_degree_or_course: Mapped[str] = mapped_column(String(200), nullable=False)
    claimed_department: Mapped[str] = mapped_column(String(150), nullable=False)
    claimed_graduation_year: Mapped[int] = mapped_column(Integer, nullable=False)
    claimed_issue_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    certificate_type: Mapped[CertificateType] = mapped_column(
        Enum(CertificateType, native_enum=False, length=32),
        nullable=False,
    )
    uploaded_pdf_path: Mapped[str] = mapped_column(String(512), nullable=False)
    uploaded_pdf_hash_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    extracted_metadata_json: Mapped[dict | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )

    status: Mapped[VerificationRequestStatus] = mapped_column(
        Enum(VerificationRequestStatus, native_enum=False, length=32),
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
    resulting_certificate_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("certificates.id", ondelete="SET NULL"),
        nullable=True,
    )

from datetime import date, datetime
import uuid
from sqlalchemy import (
    JSON,
    BigInteger,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import BatchItemStatus, BatchProcessingStatus, CertificateType


class CertificateIssuanceBatch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "certificate_issuance_batches"

    batch_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    institution_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("institutions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    source_type: Mapped[str] = mapped_column(String(24), default="DIRECTORY", nullable=False)
    original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)

    certificate_type: Mapped[CertificateType] = mapped_column(
        Enum(CertificateType, native_enum=False, length=32),
        nullable=False,
    )
    template_id: Mapped[str] = mapped_column(String(64), default="classic_university", nullable=False)
    template_version: Mapped[str] = mapped_column(String(32), default="v1.0", nullable=False)
    orientation: Mapped[str] = mapped_column(String(16), default="landscape", nullable=False)
    accent_color: Mapped[str] = mapped_column(String(16), default="#312E81", nullable=False)

    shared_config_json: Mapped[dict | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )

    status: Mapped[BatchProcessingStatus] = mapped_column(
        Enum(BatchProcessingStatus, native_enum=False, length=32),
        default=BatchProcessingStatus.DRAFT,
        nullable=False,
        index=True,
    )
    total_records: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    successful_records: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_records: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    skipped_records: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cancelled_records: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failure_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    zip_storage_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    zip_generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    zip_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    zip_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    items: Mapped[list["CertificateIssuanceBatchItem"]] = relationship(
        "CertificateIssuanceBatchItem",
        back_populates="batch",
        cascade="all, delete-orphan",
        order_by="CertificateIssuanceBatchItem.row_index.asc()",
    )
    events: Mapped[list["BatchProcessingEvent"]] = relationship(
        "BatchProcessingEvent",
        back_populates="batch",
        cascade="all, delete-orphan",
        order_by="BatchProcessingEvent.created_at.desc()",
    )


class CertificateIssuanceBatchItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "certificate_issuance_batch_items"
    __table_args__ = (
        UniqueConstraint("batch_id", "row_index", name="uq_batch_item_row_index"),
    )

    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("certificate_issuance_batches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    institution_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("institutions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    certificate_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("certificates.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    row_index: Mapped[int] = mapped_column(Integer, nullable=False)
    registration_number: Mapped[str] = mapped_column(String(100), nullable=False)
    student_full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    department: Mapped[str] = mapped_column(String(150), nullable=False)
    degree_or_course: Mapped[str] = mapped_column(String(200), nullable=False)
    specialization: Mapped[str | None] = mapped_column(String(150), nullable=True)

    certificate_type: Mapped[CertificateType] = mapped_column(
        Enum(CertificateType, native_enum=False, length=32),
        nullable=False,
    )
    certificate_title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    graduation_year: Mapped[int] = mapped_column(Integer, nullable=False)
    issue_date: Mapped[date] = mapped_column(Date, nullable=False)
    academic_achievement: Mapped[str | None] = mapped_column(Text, nullable=True)
    signatory_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    signatory_designation: Mapped[str | None] = mapped_column(String(150), nullable=True)

    validation_status: Mapped[str] = mapped_column(String(32), default="VALID", nullable=False)
    validation_errors_json: Mapped[list | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )
    status: Mapped[BatchItemStatus] = mapped_column(
        Enum(BatchItemStatus, native_enum=False, length=32),
        default=BatchItemStatus.PENDING,
        nullable=False,
        index=True,
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    batch: Mapped["CertificateIssuanceBatch"] = relationship("CertificateIssuanceBatch", back_populates="items")


class BatchProcessingEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "batch_processing_events"

    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("certificate_issuance_batches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    batch_item_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("certificate_issuance_batch_items.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    event_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )

    batch: Mapped["CertificateIssuanceBatch"] = relationship("CertificateIssuanceBatch", back_populates="events")

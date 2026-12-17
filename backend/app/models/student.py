from datetime import datetime
import uuid
from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import StudentAcademicStatus, StudentLinkStatus


class StudentImportBatch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "student_import_batches"

    institution_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("institutions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    uploaded_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_format: Mapped[str] = mapped_column(String(16), nullable=False)
    total_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    imported_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    skipped_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_rows_json: Mapped[list | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )


class Student(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "students"
    __table_args__ = (
        UniqueConstraint("institution_id", "registration_number", name="uq_student_inst_regno"),
    )

    institution_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("institutions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("student_import_batches.id", ondelete="SET NULL"),
        nullable=True,
    )

    registration_number: Mapped[str] = mapped_column(String(100), nullable=False)
    roll_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    department: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    program: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    specialization: Mapped[str | None] = mapped_column(String(150), nullable=True)
    academic_year: Mapped[str | None] = mapped_column(String(32), nullable=True)
    enrollment_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    graduation_year: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)

    academic_status: Mapped[StudentAcademicStatus] = mapped_column(
        Enum(StudentAcademicStatus, native_enum=False, length=32),
        default=StudentAcademicStatus.ACTIVE,
        nullable=False,
        index=True,
    )
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)

    cgpa_or_percentage: Mapped[str | None] = mapped_column(String(32), nullable=True)
    honors_or_distinctions: Mapped[str | None] = mapped_column(String(255), nullable=True)
    photo_storage_path: Mapped[str | None] = mapped_column(String(512), nullable=True)

    link_status: Mapped[StudentLinkStatus] = mapped_column(
        Enum(StudentLinkStatus, native_enum=False, length=32),
        default=StudentLinkStatus.UNLINKED,
        nullable=False,
    )
    link_token_hash: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    link_invited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    link_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    institution: Mapped["Institution"] = relationship("Institution", back_populates="students")
    user: Mapped["User | None"] = relationship("User", back_populates="student_profiles")
    certificates: Mapped[list["Certificate"]] = relationship("Certificate", back_populates="student")

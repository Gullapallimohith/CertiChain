from datetime import datetime
import uuid
from sqlalchemy import BigInteger, Boolean, DateTime, Enum, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    DocumentVerificationStatus,
    InstitutionDocumentType,
    InstitutionStatus,
    RepresentativeInvitationStatus,
)


class Institution(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "institutions"

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    institution_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    registration_number: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    institution_type: Mapped[str] = mapped_column(String(80), nullable=False)
    affiliated_university: Mapped[str | None] = mapped_column(String(255), nullable=True)
    year_of_establishment: Mapped[int | None] = mapped_column(Integer, nullable=True)
    official_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contact_number: Mapped[str | None] = mapped_column(String(30), nullable=True)
    accreditation_details: Mapped[str | None] = mapped_column(Text, nullable=True)

    address_line: Mapped[str | None] = mapped_column(String(255), nullable=True)
    country: Mapped[str] = mapped_column(String(100), default="India", nullable=False)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    postal_code: Mapped[str | None] = mapped_column(String(32), nullable=True)

    official_domain: Mapped[str] = mapped_column(String(255), nullable=False)
    website_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    wallet_address: Mapped[str | None] = mapped_column(String(42), unique=True, nullable=True, index=True)
    wallet_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    blockchain_authorized: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    blockchain_suspended: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    blockchain_auth_tx_hash: Mapped[str | None] = mapped_column(String(66), nullable=True)
    blockchain_authorized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    logo_storage_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    seal_storage_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    signature_storage_path: Mapped[str | None] = mapped_column(String(512), nullable=True)

    status: Mapped[InstitutionStatus] = mapped_column(
        Enum(InstitutionStatus, native_enum=False, length=32),
        default=InstitutionStatus.PENDING,
        nullable=False,
        index=True,
    )
    can_issue_certificates: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    correction_requested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accreditation_disclaimer_accepted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    owner_user: Mapped["User"] = relationship(
        "User",
        back_populates="institution",
        foreign_keys=[owner_user_id],
    )
    representatives: Mapped[list["InstitutionRepresentative"]] = relationship(
        "InstitutionRepresentative",
        back_populates="institution",
        cascade="all, delete-orphan",
    )
    documents: Mapped[list["InstitutionDocument"]] = relationship(
        "InstitutionDocument",
        back_populates="institution",
        cascade="all, delete-orphan",
    )
    verification_history: Mapped[list["InstitutionVerificationHistory"]] = relationship(
        "InstitutionVerificationHistory",
        back_populates="institution",
        cascade="all, delete-orphan",
        order_by="InstitutionVerificationHistory.created_at.desc()",
    )
    students: Mapped[list["Student"]] = relationship(
        "Student",
        back_populates="institution",
        cascade="all, delete-orphan",
    )
    certificates: Mapped[list["Certificate"]] = relationship(
        "Certificate",
        back_populates="institution",
    )


class InstitutionRepresentative(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "institution_representatives"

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
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    designation: Mapped[str] = mapped_column(String(120), nullable=False)
    official_email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    phone: Mapped[str] = mapped_column(String(30), nullable=False)
    wallet_address: Mapped[str | None] = mapped_column(String(42), nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    invitation_status: Mapped[RepresentativeInvitationStatus] = mapped_column(
        Enum(RepresentativeInvitationStatus, native_enum=False, length=32),
        default=RepresentativeInvitationStatus.ACTIVE,
        nullable=False,
    )
    invitation_token_hash: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    invited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    institution: Mapped["Institution"] = relationship("Institution", back_populates="representatives")


class InstitutionDocument(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "institution_documents"

    institution_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("institutions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    uploaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    document_type: Mapped[InstitutionDocumentType] = mapped_column(
        Enum(InstitutionDocumentType, native_enum=False, length=48),
        nullable=False,
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    storage_relative_path: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    file_hash_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    verification_status: Mapped[DocumentVerificationStatus] = mapped_column(
        Enum(DocumentVerificationStatus, native_enum=False, length=32),
        default=DocumentVerificationStatus.SUBMITTED,
        nullable=False,
    )
    reviewer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    malware_scan_status: Mapped[str] = mapped_column(String(32), default="NOT_CONFIGURED", nullable=False)

    institution: Mapped["Institution"] = relationship("Institution", back_populates="documents")


class InstitutionVerificationHistory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "institution_verification_history"

    institution_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("institutions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    previous_status: Mapped[str] = mapped_column(String(32), nullable=False)
    new_status: Mapped[str] = mapped_column(String(32), nullable=False)
    action_type: Mapped[str] = mapped_column(String(48), nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    remarks: Mapped[str | None] = mapped_column(Text, nullable=True)

    institution: Mapped["Institution"] = relationship("Institution", back_populates="verification_history")

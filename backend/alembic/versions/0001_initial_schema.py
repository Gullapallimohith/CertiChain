"""Initial CertiChain Phase 3 database schema

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-16
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_role", "users", ["role"], unique=False)

    op.create_table(
        "revoked_tokens",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("jti", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_revoked_tokens_jti", "revoked_tokens", ["jti"], unique=True)
    op.create_index("ix_revoked_tokens_user_id", "revoked_tokens", ["user_id"], unique=False)

    op.create_table(
        "institutions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("institution_code", sa.String(length=32), nullable=False),
        sa.Column("registration_number", sa.String(length=100), nullable=False),
        sa.Column("institution_type", sa.String(length=80), nullable=False),
        sa.Column("country", sa.String(length=100), nullable=False, server_default="India"),
        sa.Column("state", sa.String(length=100), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=True),
        sa.Column("official_domain", sa.String(length=255), nullable=False),
        sa.Column("website_url", sa.String(length=255), nullable=True),
        sa.Column("wallet_address", sa.String(length=42), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="PENDING"),
        sa.Column("can_issue_certificates", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("status_reason", sa.Text(), nullable=True),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accreditation_disclaimer_accepted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("owner_user_id"),
        sa.UniqueConstraint("registration_number"),
    )
    op.create_index("ix_institutions_institution_code", "institutions", ["institution_code"], unique=True)
    op.create_index("ix_institutions_name", "institutions", ["name"], unique=False)
    op.create_index("ix_institutions_status", "institutions", ["status"], unique=False)
    op.create_index("ix_institutions_wallet_address", "institutions", ["wallet_address"], unique=True)

    op.create_table(
        "institution_representatives",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("institution_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("designation", sa.String(length=120), nullable=False),
        sa.Column("official_email", sa.String(length=255), nullable=False),
        sa.Column("phone", sa.String(length=30), nullable=False),
        sa.Column("wallet_address", sa.String(length=42), nullable=True),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_institution_representatives_institution_id",
        "institution_representatives",
        ["institution_id"],
        unique=False,
    )

    op.create_table(
        "students",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("institution_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("registration_number", sa.String(length=100), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("department", sa.String(length=150), nullable=False),
        sa.Column("program", sa.String(length=150), nullable=False),
        sa.Column("enrollment_year", sa.Integer(), nullable=True),
        sa.Column("graduation_year", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "registration_number", name="uq_student_inst_regno"),
    )
    op.create_index("ix_students_email", "students", ["email"], unique=False)
    op.create_index("ix_students_institution_id", "students", ["institution_id"], unique=False)
    op.create_index("ix_students_user_id", "students", ["user_id"], unique=False)

    op.create_table(
        "certificates",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("certificate_code", sa.String(length=64), nullable=False),
        sa.Column("institution_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("issued_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("certificate_type", sa.String(length=32), nullable=False),
        sa.Column("credential_origin", sa.String(length=40), nullable=False),
        sa.Column("degree_or_course", sa.String(length=200), nullable=False),
        sa.Column("department", sa.String(length=150), nullable=False),
        sa.Column("graduation_year", sa.Integer(), nullable=False),
        sa.Column("issue_date", sa.Date(), nullable=False),
        sa.Column("document_hash_sha256", sa.String(length=64), nullable=False),
        sa.Column("pdf_storage_path", sa.String(length=512), nullable=False),
        sa.Column("qr_storage_path", sa.String(length=512), nullable=False),
        sa.Column("verification_url", sa.String(length=512), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("blockchain_tx_hash", sa.String(length=66), nullable=True),
        sa.Column("blockchain_block_number", sa.BigInteger(), nullable=True),
        sa.Column("issuer_wallet_address", sa.String(length=42), nullable=True),
        sa.Column("on_chain_anchored", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("download_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["issued_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("blockchain_tx_hash"),
        sa.UniqueConstraint(
            "institution_id",
            "student_id",
            "certificate_type",
            "degree_or_course",
            "graduation_year",
            name="uq_certificate_no_duplicate",
        ),
    )
    op.create_index("ix_certificates_certificate_code", "certificates", ["certificate_code"], unique=True)
    op.create_index("ix_certificates_document_hash_sha256", "certificates", ["document_hash_sha256"], unique=True)
    op.create_index("ix_certificates_institution_id", "certificates", ["institution_id"], unique=False)
    op.create_index("ix_certificates_status", "certificates", ["status"], unique=False)
    op.create_index("ix_certificates_student_id", "certificates", ["student_id"], unique=False)

    op.create_table(
        "certificate_verification_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("request_code", sa.String(length=64), nullable=False),
        sa.Column("student_user_id", sa.Uuid(), nullable=False),
        sa.Column("target_institution_id", sa.Uuid(), nullable=False),
        sa.Column("claimed_registration_number", sa.String(length=100), nullable=False),
        sa.Column("claimed_student_name", sa.String(length=150), nullable=False),
        sa.Column("claimed_degree_or_course", sa.String(length=200), nullable=False),
        sa.Column("claimed_department", sa.String(length=150), nullable=False),
        sa.Column("claimed_graduation_year", sa.Integer(), nullable=False),
        sa.Column("claimed_issue_date", sa.Date(), nullable=True),
        sa.Column("certificate_type", sa.String(length=32), nullable=False),
        sa.Column("uploaded_pdf_path", sa.String(length=512), nullable=False),
        sa.Column("uploaded_pdf_hash_sha256", sa.String(length=64), nullable=False),
        sa.Column(
            "extracted_metadata_json",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("reviewed_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_notes", sa.Text(), nullable=True),
        sa.Column("resulting_certificate_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["resulting_certificate_id"], ["certificates.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["student_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_institution_id"], ["institutions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_certificate_verification_requests_request_code",
        "certificate_verification_requests",
        ["request_code"],
        unique=True,
    )
    op.create_index(
        "ix_certificate_verification_requests_status",
        "certificate_verification_requests",
        ["status"],
        unique=False,
    )
    op.create_index(
        "ix_certificate_verification_requests_student_user_id",
        "certificate_verification_requests",
        ["student_user_id"],
        unique=False,
    )
    op.create_index(
        "ix_certificate_verification_requests_target_institution_id",
        "certificate_verification_requests",
        ["target_institution_id"],
        unique=False,
    )
    op.create_index(
        "ix_certificate_verification_requests_uploaded_pdf_hash_sha256",
        "certificate_verification_requests",
        ["uploaded_pdf_hash_sha256"],
        unique=False,
    )

    op.create_table(
        "certificate_revocations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("certificate_id", sa.Uuid(), nullable=False),
        sa.Column("requested_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("institution_status_at_request", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("request_status", sa.String(length=32), nullable=False),
        sa.Column("requires_admin_approval", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_emergency_admin_action", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("reviewed_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("blockchain_tx_hash", sa.String(length=66), nullable=True),
        sa.Column("blockchain_block_number", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["certificate_id"], ["certificates.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("blockchain_tx_hash"),
    )
    op.create_index("ix_certificate_revocations_certificate_id", "certificate_revocations", ["certificate_id"], unique=False)
    op.create_index("ix_certificate_revocations_request_status", "certificate_revocations", ["request_status"], unique=False)

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("actor_role", sa.String(length=32), nullable=True),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=True),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column(
            "metadata_json",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"], unique=False)
    op.create_index("ix_audit_logs_actor_user_id", "audit_logs", ["actor_user_id"], unique=False)
    op.create_index("ix_audit_logs_entity_id", "audit_logs", ["entity_id"], unique=False)
    op.create_index("ix_audit_logs_entity_type", "audit_logs", ["entity_type"], unique=False)


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_table("certificate_revocations")
    op.drop_table("certificate_verification_requests")
    op.drop_table("certificates")
    op.drop_table("students")
    op.drop_table("institution_representatives")
    op.drop_table("institutions")
    op.drop_table("revoked_tokens")
    op.drop_table("users")

"""Phase 9 bulk certificate issuance, revocation governance & analytics

Revision ID: 0006_phase9_bulk_rev_analytics
Revises: 0005_phase8_legacy_verification
Create Date: 2026-12-17
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0006_phase9_bulk_rev_analytics"
down_revision: Union[str, None] = "0005_phase8_legacy_verification"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    json_type = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")

    op.create_table(
        "certificate_issuance_batches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("batch_code", sa.String(length=64), nullable=False),
        sa.Column("institution_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("source_type", sa.String(length=24), server_default="DIRECTORY", nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=True),
        sa.Column("certificate_type", sa.String(length=32), nullable=False),
        sa.Column("template_id", sa.String(length=64), server_default="classic_university", nullable=False),
        sa.Column("template_version", sa.String(length=32), server_default="v1.0", nullable=False),
        sa.Column("orientation", sa.String(length=16), server_default="landscape", nullable=False),
        sa.Column("accent_color", sa.String(length=16), server_default="#312E81", nullable=False),
        sa.Column("shared_config_json", json_type, nullable=True),
        sa.Column("status", sa.String(length=32), server_default="DRAFT", nullable=False),
        sa.Column("total_records", sa.Integer(), server_default="0", nullable=False),
        sa.Column("successful_records", sa.Integer(), server_default="0", nullable=False),
        sa.Column("failed_records", sa.Integer(), server_default="0", nullable=False),
        sa.Column("skipped_records", sa.Integer(), server_default="0", nullable=False),
        sa.Column("cancelled_records", sa.Integer(), server_default="0", nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_summary", sa.Text(), nullable=True),
        sa.Column("zip_storage_path", sa.String(length=512), nullable=True),
        sa.Column("zip_generated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("zip_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("zip_size_bytes", sa.BigInteger(), nullable=True),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("batch_code", name="uq_batch_code"),
    )
    op.create_index("ix_cert_batches_batch_code", "certificate_issuance_batches", ["batch_code"])
    op.create_index("ix_cert_batches_institution_id", "certificate_issuance_batches", ["institution_id"])
    op.create_index("ix_cert_batches_status", "certificate_issuance_batches", ["status"])

    op.create_table(
        "certificate_issuance_batch_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("institution_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=True),
        sa.Column("certificate_id", sa.Uuid(), nullable=True),
        sa.Column("row_index", sa.Integer(), nullable=False),
        sa.Column("registration_number", sa.String(length=100), nullable=False),
        sa.Column("student_full_name", sa.String(length=150), nullable=False),
        sa.Column("department", sa.String(length=150), nullable=False),
        sa.Column("degree_or_course", sa.String(length=200), nullable=False),
        sa.Column("specialization", sa.String(length=150), nullable=True),
        sa.Column("certificate_type", sa.String(length=32), nullable=False),
        sa.Column("certificate_title", sa.String(length=200), nullable=True),
        sa.Column("graduation_year", sa.Integer(), nullable=False),
        sa.Column("issue_date", sa.Date(), nullable=False),
        sa.Column("academic_achievement", sa.Text(), nullable=True),
        sa.Column("signatory_name", sa.String(length=150), nullable=True),
        sa.Column("signatory_designation", sa.String(length=150), nullable=True),
        sa.Column("validation_status", sa.String(length=32), server_default="VALID", nullable=False),
        sa.Column("validation_errors_json", json_type, nullable=True),
        sa.Column("status", sa.String(length=32), server_default="PENDING", nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("retry_count", sa.Integer(), server_default="0", nullable=False),
        sa.ForeignKeyConstraint(["batch_id"], ["certificate_issuance_batches.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["certificate_id"], ["certificates.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("batch_id", "row_index", name="uq_batch_item_row_index"),
    )
    op.create_index("ix_batch_items_batch_id", "certificate_issuance_batch_items", ["batch_id"])
    op.create_index("ix_batch_items_institution_id", "certificate_issuance_batch_items", ["institution_id"])
    op.create_index("ix_batch_items_student_id", "certificate_issuance_batch_items", ["student_id"])
    op.create_index("ix_batch_items_certificate_id", "certificate_issuance_batch_items", ["certificate_id"])
    op.create_index("ix_batch_items_status", "certificate_issuance_batch_items", ["status"])

    op.create_table(
        "batch_processing_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("batch_item_id", sa.Uuid(), nullable=True),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("event_type", sa.String(length=48), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("metadata_json", json_type, nullable=True),
        sa.ForeignKeyConstraint(["batch_id"], ["certificate_issuance_batches.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["batch_item_id"], ["certificate_issuance_batch_items.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_batch_events_batch_id", "batch_processing_events", ["batch_id"])
    op.create_index("ix_batch_events_event_type", "batch_processing_events", ["event_type"])

    op.add_column("certificates", sa.Column("replacement_status", sa.String(length=48), nullable=True))
    op.add_column("certificates", sa.Column("batch_id", sa.Uuid(), nullable=True))
    op.add_column("certificates", sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("certificates", sa.Column("revocation_reason_code", sa.String(length=48), nullable=True))
    op.add_column("certificates", sa.Column("revocation_tx_hash", sa.String(length=66), nullable=True))
    op.create_foreign_key(
        "fk_certificates_batch_id",
        "certificates",
        "certificate_issuance_batches",
        ["batch_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_certificates_batch_id", "certificates", ["batch_id"])

    op.add_column("certificate_revocations", sa.Column("request_code", sa.String(length=64), nullable=True))
    op.add_column("certificate_revocations", sa.Column("institution_id", sa.Uuid(), nullable=True))
    op.add_column("certificate_revocations", sa.Column("credential_origin", sa.String(length=40), nullable=True))
    op.add_column(
        "certificate_revocations",
        sa.Column("reason_code", sa.String(length=48), server_default="OTHER_AUTHORIZED_REASON", nullable=False),
    )
    op.add_column(
        "certificate_revocations",
        sa.Column("reason_code_uint8", sa.Integer(), server_default="6", nullable=False),
    )
    op.add_column("certificate_revocations", sa.Column("evidence_notes", sa.Text(), nullable=True))
    op.add_column("certificate_revocations", sa.Column("supporting_doc_path", sa.String(length=512), nullable=True))
    op.add_column("certificate_revocations", sa.Column("supporting_doc_filename", sa.String(length=255), nullable=True))
    op.add_column("certificate_revocations", sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("certificate_revocations", sa.Column("chain_id", sa.Integer(), nullable=True))
    op.add_column("certificate_revocations", sa.Column("network_name", sa.String(length=64), nullable=True))
    op.add_column("certificate_revocations", sa.Column("contract_address", sa.String(length=42), nullable=True))
    op.add_column("certificate_revocations", sa.Column("tx_status", sa.String(length=32), nullable=True))
    op.add_column("certificate_revocations", sa.Column("failure_reason", sa.Text(), nullable=True))
    op.create_foreign_key(
        "fk_cert_revocations_institution_id",
        "certificate_revocations",
        "institutions",
        ["institution_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_unique_constraint("uq_cert_revocations_request_code", "certificate_revocations", ["request_code"])
    op.create_index("ix_cert_revocations_institution_id", "certificate_revocations", ["institution_id"])
    op.create_index(
        "uq_active_revocation_per_certificate",
        "certificate_revocations",
        ["certificate_id"],
        unique=True,
        postgresql_where=sa.text(
            "request_status IN ("
            "'REQUESTED', 'UNDER_REVIEW', 'PENDING_ADMIN_APPROVAL', "
            "'APPROVED', 'AWAITING_SIGNATURE', 'BLOCKCHAIN_PENDING'"
            ")"
        ),
    )

    op.create_table(
        "revocation_review_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("revocation_id", sa.Uuid(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("actor_role", sa.String(length=32), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("previous_status", sa.String(length=32), nullable=True),
        sa.Column("new_status", sa.String(length=32), nullable=False),
        sa.Column("remarks", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["revocation_id"], ["certificate_revocations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_revocation_history_revocation_id", "revocation_review_history", ["revocation_id"])

    op.add_column("blockchain_transactions", sa.Column("batch_id", sa.Uuid(), nullable=True))
    op.add_column("blockchain_transactions", sa.Column("revocation_request_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_blockchain_tx_batch_id",
        "blockchain_transactions",
        "certificate_issuance_batches",
        ["batch_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_blockchain_tx_revocation_id",
        "blockchain_transactions",
        "certificate_revocations",
        ["revocation_request_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_blockchain_tx_batch_id", "blockchain_transactions", ["batch_id"])
    op.create_index("ix_blockchain_tx_revocation_id", "blockchain_transactions", ["revocation_request_id"])
    op.create_index(
        "uq_active_cert_revocation_tx",
        "blockchain_transactions",
        ["certificate_id"],
        unique=True,
        postgresql_where=sa.text(
            "certificate_id IS NOT NULL "
            "AND transaction_type = 'REVOKE_CERTIFICATE' "
            "AND status IN ('AWAITING_SIGNATURE', 'SUBMITTED', 'CONFIRMING', 'CONFIRMED')"
        ),
    )


def downgrade() -> None:
    op.drop_index("uq_active_cert_revocation_tx", table_name="blockchain_transactions")
    op.drop_index("ix_blockchain_tx_revocation_id", table_name="blockchain_transactions")
    op.drop_index("ix_blockchain_tx_batch_id", table_name="blockchain_transactions")
    op.drop_constraint("fk_blockchain_tx_revocation_id", "blockchain_transactions", type_="foreignkey")
    op.drop_constraint("fk_blockchain_tx_batch_id", "blockchain_transactions", type_="foreignkey")
    op.drop_column("blockchain_transactions", "revocation_request_id")
    op.drop_column("blockchain_transactions", "batch_id")

    op.drop_index("ix_revocation_history_revocation_id", table_name="revocation_review_history")
    op.drop_table("revocation_review_history")

    op.drop_index("uq_active_revocation_per_certificate", table_name="certificate_revocations")
    op.drop_index("ix_cert_revocations_institution_id", table_name="certificate_revocations")
    op.drop_constraint("uq_cert_revocations_request_code", "certificate_revocations", type_="unique")
    op.drop_constraint("fk_cert_revocations_institution_id", "certificate_revocations", type_="foreignkey")
    for col in (
        "failure_reason",
        "tx_status",
        "contract_address",
        "network_name",
        "chain_id",
        "completed_at",
        "supporting_doc_filename",
        "supporting_doc_path",
        "evidence_notes",
        "reason_code_uint8",
        "reason_code",
        "credential_origin",
        "institution_id",
        "request_code",
    ):
        op.drop_column("certificate_revocations", col)

    op.drop_index("ix_certificates_batch_id", table_name="certificates")
    op.drop_constraint("fk_certificates_batch_id", "certificates", type_="foreignkey")
    for col in ("revocation_tx_hash", "revocation_reason_code", "revoked_at", "batch_id", "replacement_status"):
        op.drop_column("certificates", col)

    op.drop_index("ix_batch_events_event_type", table_name="batch_processing_events")
    op.drop_index("ix_batch_events_batch_id", table_name="batch_processing_events")
    op.drop_table("batch_processing_events")

    op.drop_index("ix_batch_items_status", table_name="certificate_issuance_batch_items")
    op.drop_index("ix_batch_items_certificate_id", table_name="certificate_issuance_batch_items")
    op.drop_index("ix_batch_items_student_id", table_name="certificate_issuance_batch_items")
    op.drop_index("ix_batch_items_institution_id", table_name="certificate_issuance_batch_items")
    op.drop_index("ix_batch_items_batch_id", table_name="certificate_issuance_batch_items")
    op.drop_table("certificate_issuance_batch_items")

    op.drop_index("ix_cert_batches_status", table_name="certificate_issuance_batches")
    op.drop_index("ix_cert_batches_institution_id", table_name="certificate_issuance_batches")
    op.drop_index("ix_cert_batches_batch_code", table_name="certificate_issuance_batches")
    op.drop_table("certificate_issuance_batches")

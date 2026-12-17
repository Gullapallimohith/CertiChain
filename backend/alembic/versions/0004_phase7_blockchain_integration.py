"""Phase 7 live blockchain integration, wallet ownership, transactions & reconciliation

Revision ID: 0004_phase7_blockchain
Revises: 0003_phase5_students_certs
Create Date: 2026-12-17
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0004_phase7_blockchain"
down_revision: Union[str, None] = "0003_phase5_students_certs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Institutions blockchain extensions
    op.add_column("institutions", sa.Column("wallet_verified", sa.Boolean(), server_default=sa.text("false"), nullable=False))
    op.add_column("institutions", sa.Column("blockchain_authorized", sa.Boolean(), server_default=sa.text("false"), nullable=False))
    op.add_column("institutions", sa.Column("blockchain_suspended", sa.Boolean(), server_default=sa.text("false"), nullable=False))
    op.add_column("institutions", sa.Column("blockchain_auth_tx_hash", sa.String(length=66), nullable=True))
    op.add_column("institutions", sa.Column("blockchain_authorized_at", sa.DateTime(timezone=True), nullable=True))

    # Certificates blockchain extensions
    op.add_column("certificates", sa.Column("on_chain_certificate_id", sa.String(length=66), nullable=True))
    op.add_column("certificates", sa.Column("blockchain_registered_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("certificates", sa.Column("blockchain_network", sa.String(length=64), nullable=True))
    op.add_column("certificates", sa.Column("blockchain_chain_id", sa.Integer(), nullable=True))
    op.add_column("certificates", sa.Column("blockchain_contract_address", sa.String(length=42), nullable=True))
    op.add_column("certificates", sa.Column("reconciliation_required", sa.Boolean(), server_default=sa.text("false"), nullable=False))
    op.create_index("ix_certificates_on_chain_certificate_id", "certificates", ["on_chain_certificate_id"])
    op.create_index("ix_certificates_reconciliation_required", "certificates", ["reconciliation_required"])

    # blockchain_deployments
    op.create_table(
        "blockchain_deployments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("network_name", sa.String(length=64), nullable=False),
        sa.Column("chain_id", sa.Integer(), nullable=False),
        sa.Column("contract_address", sa.String(length=42), nullable=False),
        sa.Column("deployment_tx_hash", sa.String(length=66), nullable=False),
        sa.Column("deployment_block_number", sa.BigInteger(), nullable=False),
        sa.Column("deployment_block_hash", sa.String(length=66), nullable=False),
        sa.Column("deployed_at_iso", sa.String(length=64), nullable=True),
        sa.Column("abi_hash_sha256", sa.String(length=64), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="ACTIVE", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chain_id", "contract_address", "deployment_block_hash", name="uq_deployment_identity"),
    )
    op.create_index("ix_blockchain_deployments_chain_id", "blockchain_deployments", ["chain_id"])
    op.create_index("ix_blockchain_deployments_contract_address", "blockchain_deployments", ["contract_address"])
    op.create_index("ix_blockchain_deployments_deployment_block_hash", "blockchain_deployments", ["deployment_block_hash"])
    op.create_index("ix_blockchain_deployments_is_active", "blockchain_deployments", ["is_active"])

    # institution_wallets
    op.create_table(
        "institution_wallets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("institution_id", sa.Uuid(), nullable=False),
        sa.Column("wallet_address", sa.String(length=42), nullable=False),
        sa.Column("is_primary", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("ownership_verified", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verified_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("blockchain_auth_status", sa.String(length=32), server_default="NOT_AUTHORIZED", nullable=False),
        sa.Column("auth_tx_hash", sa.String(length=66), nullable=True),
        sa.Column("authorized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("suspended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("change_reason", sa.Text(), nullable=True),
        sa.Column("is_dev_wallet", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["verified_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_institution_wallets_institution_id", "institution_wallets", ["institution_id"])
    op.create_index("ix_institution_wallets_wallet_address", "institution_wallets", ["wallet_address"])
    op.create_index("ix_institution_wallets_is_active", "institution_wallets", ["is_active"])
    op.create_index("ix_institution_wallets_blockchain_auth_status", "institution_wallets", ["blockchain_auth_status"])
    op.create_index(
        "uq_active_institution_wallet_address",
        "institution_wallets",
        ["wallet_address"],
        unique=True,
        postgresql_where=sa.text("is_active = true"),
    )
    op.create_index(
        "uq_one_active_primary_wallet_per_inst",
        "institution_wallets",
        ["institution_id"],
        unique=True,
        postgresql_where=sa.text("is_active = true AND is_primary = true"),
    )

    # wallet_ownership_challenges
    op.create_table(
        "wallet_ownership_challenges",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("institution_id", sa.Uuid(), nullable=False),
        sa.Column("requested_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("wallet_address", sa.String(length=42), nullable=False),
        sa.Column("nonce", sa.String(length=64), nullable=False),
        sa.Column("challenge_message", sa.Text(), nullable=False),
        sa.Column("chain_id", sa.Integer(), nullable=False),
        sa.Column("is_change_request", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("change_reason", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("signature_hash", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("nonce"),
    )
    op.create_index("ix_wallet_ownership_challenges_institution_id", "wallet_ownership_challenges", ["institution_id"])
    op.create_index("ix_wallet_ownership_challenges_wallet_address", "wallet_ownership_challenges", ["wallet_address"])
    op.create_index("ix_wallet_ownership_challenges_nonce", "wallet_ownership_challenges", ["nonce"])
    op.create_index("ix_wallet_ownership_challenges_expires_at", "wallet_ownership_challenges", ["expires_at"])
    op.create_index("ix_wallet_ownership_challenges_consumed", "wallet_ownership_challenges", ["consumed"])

    # blockchain_transactions
    op.create_table(
        "blockchain_transactions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("transaction_type", sa.String(length=40), nullable=False),
        sa.Column("tx_hash", sa.String(length=66), nullable=True),
        sa.Column("certificate_id", sa.Uuid(), nullable=True),
        sa.Column("institution_id", sa.Uuid(), nullable=True),
        sa.Column("initiated_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("chain_id", sa.Integer(), nullable=False),
        sa.Column("network_name", sa.String(length=64), server_default="docker", nullable=False),
        sa.Column("contract_address", sa.String(length=42), nullable=False),
        sa.Column("deployment_block_hash", sa.String(length=66), nullable=True),
        sa.Column("sender_wallet", sa.String(length=42), nullable=False),
        sa.Column("target_wallet", sa.String(length=42), nullable=True),
        sa.Column("on_chain_certificate_id", sa.String(length=66), nullable=True),
        sa.Column("document_hash_bytes32", sa.String(length=66), nullable=True),
        sa.Column("block_number", sa.BigInteger(), nullable=True),
        sa.Column("block_hash", sa.String(length=66), nullable=True),
        sa.Column("gas_used", sa.BigInteger(), nullable=True),
        sa.Column("confirmation_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("required_confirmations", sa.Integer(), server_default="1", nullable=False),
        sa.Column("status", sa.String(length=32), server_default="NOT_SUBMITTED", nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("raw_event_verified", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("nonce_used", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["certificate_id"], ["certificates.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["initiated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_blockchain_transactions_transaction_type", "blockchain_transactions", ["transaction_type"])
    op.create_index("ix_blockchain_transactions_tx_hash", "blockchain_transactions", ["tx_hash"])
    op.create_index("ix_blockchain_transactions_certificate_id", "blockchain_transactions", ["certificate_id"])
    op.create_index("ix_blockchain_transactions_institution_id", "blockchain_transactions", ["institution_id"])
    op.create_index("ix_blockchain_transactions_on_chain_certificate_id", "blockchain_transactions", ["on_chain_certificate_id"])
    op.create_index("ix_blockchain_transactions_status", "blockchain_transactions", ["status"])
    op.create_index(
        "uq_chain_contract_tx_hash",
        "blockchain_transactions",
        ["chain_id", "contract_address", "tx_hash"],
        unique=True,
        postgresql_where=sa.text("tx_hash IS NOT NULL"),
    )
    op.create_index(
        "uq_active_cert_registration_tx",
        "blockchain_transactions",
        ["certificate_id"],
        unique=True,
        postgresql_where=sa.text(
            "certificate_id IS NOT NULL "
            "AND transaction_type = 'REGISTER_CERTIFICATE' "
            "AND status IN ('AWAITING_SIGNATURE', 'SUBMITTED', 'CONFIRMING', 'CONFIRMED')"
        ),
    )

    # blockchain_reconciliation_records
    op.create_table(
        "blockchain_reconciliation_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("entity_type", sa.String(length=32), nullable=False),
        sa.Column("certificate_id", sa.Uuid(), nullable=True),
        sa.Column("institution_id", sa.Uuid(), nullable=True),
        sa.Column("issue_type", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=16), server_default="WARNING", nullable=False),
        sa.Column("status", sa.String(length=24), server_default="OPEN", nullable=False),
        sa.Column("expected_state_json", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=True),
        sa.Column("observed_state_json", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=True),
        sa.Column("resolution_notes", sa.Text(), nullable=True),
        sa.Column("resolved_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["certificate_id"], ["certificates.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["resolved_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_blockchain_reconciliation_records_certificate_id", "blockchain_reconciliation_records", ["certificate_id"])
    op.create_index("ix_blockchain_reconciliation_records_institution_id", "blockchain_reconciliation_records", ["institution_id"])
    op.create_index("ix_blockchain_reconciliation_records_issue_type", "blockchain_reconciliation_records", ["issue_type"])
    op.create_index("ix_blockchain_reconciliation_records_status", "blockchain_reconciliation_records", ["status"])

    # verification_history
    op.create_table(
        "verification_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("verifier_user_id", sa.Uuid(), nullable=True),
        sa.Column("certificate_code", sa.String(length=64), nullable=False),
        sa.Column("certificate_id", sa.Uuid(), nullable=True),
        sa.Column("verification_method", sa.String(length=32), nullable=False),
        sa.Column("result_status", sa.String(length=48), nullable=False),
        sa.Column("masked_student_name", sa.String(length=160), nullable=True),
        sa.Column("institution_name", sa.String(length=255), nullable=True),
        sa.Column("tx_hash", sa.String(length=66), nullable=True),
        sa.Column("chain_id", sa.Integer(), nullable=True),
        sa.Column("pdf_sha256_checked", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["certificate_id"], ["certificates.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["verifier_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_verification_history_verifier_user_id", "verification_history", ["verifier_user_id"])
    op.create_index("ix_verification_history_certificate_code", "verification_history", ["certificate_code"])
    op.create_index("ix_verification_history_certificate_id", "verification_history", ["certificate_id"])


def downgrade() -> None:
    op.drop_table("verification_history")
    op.drop_table("blockchain_reconciliation_records")
    op.drop_table("blockchain_transactions")
    op.drop_table("wallet_ownership_challenges")
    op.drop_table("institution_wallets")
    op.drop_table("blockchain_deployments")
    op.drop_index("ix_certificates_reconciliation_required", table_name="certificates")
    op.drop_index("ix_certificates_on_chain_certificate_id", table_name="certificates")
    op.drop_column("certificates", "reconciliation_required")
    op.drop_column("certificates", "blockchain_contract_address")
    op.drop_column("certificates", "blockchain_chain_id")
    op.drop_column("certificates", "blockchain_network")
    op.drop_column("certificates", "blockchain_registered_at")
    op.drop_column("certificates", "on_chain_certificate_id")
    op.drop_column("institutions", "blockchain_authorized_at")
    op.drop_column("institutions", "blockchain_auth_tx_hash")
    op.drop_column("institutions", "blockchain_suspended")
    op.drop_column("institutions", "blockchain_authorized")
    op.drop_column("institutions", "wallet_verified")

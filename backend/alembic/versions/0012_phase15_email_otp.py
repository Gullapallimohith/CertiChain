"""Phase 15 Passwordless Email OTP challenge persistence

Revision ID: 0012_phase15_email_otp
Revises: 0011_phase14_oauth_identities
Create Date: 2026-12-26
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0012_phase15_email_otp"
down_revision: Union[str, None] = "0011_phase14_oauth_identities"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "email_otp_challenges",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("otp_hash", sa.String(length=128), nullable=False),
        sa.Column("salt", sa.String(length=64), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("max_attempts", sa.Integer(), server_default="5", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resend_available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("invalidated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("client_language", sa.String(length=16), nullable=True),
        sa.Column("client_theme", sa.String(length=16), nullable=True),
        sa.Column("requested_ip", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_email_otp_challenges_email", "email_otp_challenges", ["email"])
    op.create_index("ix_email_otp_challenges_expires_at", "email_otp_challenges", ["expires_at"])
    op.create_index("ix_email_otp_challenges_created_at", "email_otp_challenges", ["created_at"])
    op.create_index("ix_email_otp_email_created", "email_otp_challenges", ["email", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_email_otp_email_created", table_name="email_otp_challenges")
    op.drop_index("ix_email_otp_challenges_created_at", table_name="email_otp_challenges")
    op.drop_index("ix_email_otp_challenges_expires_at", table_name="email_otp_challenges")
    op.drop_index("ix_email_otp_challenges_email", table_name="email_otp_challenges")
    op.drop_table("email_otp_challenges")

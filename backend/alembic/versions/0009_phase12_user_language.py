"""Phase 12 user language preference persistence

Revision ID: 0009_phase12_user_language
Revises: 0008_phase11_receipts
Create Date: 2026-12-24
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0009_phase12_user_language"
down_revision: Union[str, None] = "0008_phase11_receipts"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "preferred_language",
            sa.String(length=16),
            server_default="en",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "preferred_language")

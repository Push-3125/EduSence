"""Add ai_data_consent and ai_consent_accepted_at columns to users table for Student AI Consent.

Revision ID: 0020_add_user_ai_data_consent
Revises: 0019_drop_dead_assignment_cols
Create Date: 2026-12-02 18:10:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020_add_user_ai_data_consent"
down_revision: str | None = "0019_drop_dead_assignment_cols"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "ai_data_consent",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "ai_consent_accepted_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "ai_consent_accepted_at")
    op.drop_column("users", "ai_data_consent")

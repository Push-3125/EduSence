"""Add is_manual_schedule flag on exams to protect user-edited exam dates from worker recalculation.

Revision ID: 0013_exam_manual_schedule
Revises: 0012_qa_fixes_lifecycle
Create Date: 2026-11-18 22:05:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0013_exam_manual_schedule"
down_revision: str | None = "0012_qa_fixes_lifecycle"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "exams",
        sa.Column(
            "is_manual_schedule",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("exams", "is_manual_schedule")

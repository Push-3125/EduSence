"""Add confidence_score, needs_review, and cited_chunk_ids to practice_answer_results.

Revision ID: 0014_practice_answer_jev
Revises: 0013_exam_manual_schedule
Create Date: 2026-11-19 09:20:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0014_practice_answer_jev"
down_revision: str | None = "0013_exam_manual_schedule"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "practice_answer_results",
        sa.Column("confidence_score", sa.Float(), nullable=True),
    )
    op.add_column(
        "practice_answer_results",
        sa.Column(
            "needs_review",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column(
        "practice_answer_results",
        sa.Column(
            "cited_chunk_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("practice_answer_results", "cited_chunk_ids")
    op.drop_column("practice_answer_results", "needs_review")
    op.drop_column("practice_answer_results", "confidence_score")

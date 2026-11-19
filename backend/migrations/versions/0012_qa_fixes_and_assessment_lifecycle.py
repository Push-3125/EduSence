"""Add question_banks status/question_count/source_type, questions citation_metadata, and assignments is_system_generated.

Revision ID: 0012_qa_fixes_lifecycle
Revises: 0011_assignment_files_ai_review
Create Date: 2026-11-18 20:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0012_qa_fixes_lifecycle"
down_revision: str | None = "0011_assignment_files_ai_review"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "question_banks",
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="ACTIVE",
            nullable=False,
        ),
    )
    op.add_column(
        "question_banks",
        sa.Column(
            "question_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )
    op.add_column(
        "question_banks",
        sa.Column("source_type", sa.String(length=30), nullable=True),
    )
    op.create_index(
        "idx_question_banks_user_status_count",
        "question_banks",
        ["user_id", "status", "question_count"],
    )

    op.add_column(
        "questions",
        sa.Column("citation_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )

    op.add_column(
        "assignments",
        sa.Column(
            "is_system_generated",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.drop_constraint("ck_assignments_status", "assignments", type_="check")
    op.create_check_constraint(
        "ck_assignments_status",
        "assignments",
        "status IN ('pending', 'in_progress', 'completed', 'ARCHIVED', 'archived')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_assignments_status", "assignments", type_="check")
    op.create_check_constraint(
        "ck_assignments_status",
        "assignments",
        "status IN ('pending', 'in_progress', 'completed')",
    )
    op.drop_column("assignments", "is_system_generated")

    op.drop_column("questions", "citation_metadata")

    op.drop_index("idx_question_banks_user_status_count", table_name="question_banks")
    op.drop_column("question_banks", "source_type")
    op.drop_column("question_banks", "question_count")
    op.drop_column("question_banks", "status")

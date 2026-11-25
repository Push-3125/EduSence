"""Add is_edited flag for inline summary editing across document, chapter, and course summaries.

Revision ID: 0015_inline_summary_edit
Revises: 0014_practice_answer_jev
Create Date: 2026-11-25 21:05:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0015_inline_summary_edit"
down_revision: str | None = "0014_practice_answer_jev"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "document_summaries",
        sa.Column(
            "is_edited",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.execute(
        "UPDATE document_summaries SET content = '(Trống)' WHERE length(btrim(content)) = 0;"
    )
    op.execute(
        "ALTER TABLE document_summaries DROP CONSTRAINT IF EXISTS ck_document_summaries_content_nonempty;"
    )
    op.create_check_constraint(
        "ck_document_summaries_content_nonempty",
        "document_summaries",
        "length(btrim(content)) > 0",
    )

    op.add_column(
        "course_chapters",
        sa.Column(
            "is_edited",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )

    op.add_column(
        "course_summaries",
        sa.Column(
            "is_edited",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("course_summaries", "is_edited")
    op.drop_column("course_chapters", "is_edited")
    op.drop_constraint(
        "ck_document_summaries_content_nonempty",
        "document_summaries",
        type_="check",
    )
    op.drop_column("document_summaries", "is_edited")

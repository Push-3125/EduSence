"""Add generating_started_at timestamp column to course_chapters for stale-lock recovery.

Revision ID: 0024_add_chapter_generating_started_at
Revises: 0023_chapter_decoupling_expand
Create Date: 2026-12-12 20:15:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024_generating_started_at"
down_revision: str | None = "0023_chapter_decoupling_expand"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "course_chapters",
        sa.Column("generating_started_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("course_chapters", "generating_started_at")

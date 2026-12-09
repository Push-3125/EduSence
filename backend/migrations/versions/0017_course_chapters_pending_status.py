"""Allow 'pending' status on course_chapters for Method A on-demand summarization (QĐ #8).

Revision ID: 0017_chapter_pending_status
Revises: 0016_drop_assignments_tables
Create Date: 2026-11-30 00:05:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0017_chapter_pending_status"
down_revision: str | None = "0016_drop_assignments_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE course_chapters DROP CONSTRAINT IF EXISTS ck_course_chapters_status"
    )
    op.execute(
        "ALTER TABLE course_chapters ADD CONSTRAINT ck_course_chapters_status "
        "CHECK (status IN ('pending', 'generating', 'ready', 'failed'))"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE course_chapters SET status = 'failed' WHERE status = 'pending'"
    )
    op.execute(
        "ALTER TABLE course_chapters DROP CONSTRAINT IF EXISTS ck_course_chapters_status"
    )
    op.execute(
        "ALTER TABLE course_chapters ADD CONSTRAINT ck_course_chapters_status "
        "CHECK (status IN ('generating', 'ready', 'failed'))"
    )

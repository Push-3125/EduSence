"""Expand practice attempts status constraint and notifications category for async grading.

Revision ID: 0006_practice_grading_and_notif
Revises: 0005_webhook_events_ledger
Create Date: 2026-11-10 14:45:00.000000
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0006_practice_grading_and_notif"
down_revision: str | None = "0005_webhook_events_ledger"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_UPGRADE_STATEMENTS: tuple[str, ...] = (
    # 1. Expand practice_attempts status check constraint to include 'grading' and 'grading_failed'
    """
    ALTER TABLE practice_attempts
        DROP CONSTRAINT IF EXISTS ck_practice_attempts_status;
    """,
    """
    ALTER TABLE practice_attempts
        ADD CONSTRAINT ck_practice_attempts_status
        CHECK (status IN ('in_progress', 'submitted', 'grading', 'graded', 'failed', 'grading_failed'));
    """,
    # 2. Expand notifications category check constraint to include 'practice'
    """
    ALTER TABLE notifications
        DROP CONSTRAINT IF EXISTS ck_notifications_category;
    """,
    """
    ALTER TABLE notifications
        ADD CONSTRAINT ck_notifications_category
        CHECK (category IN ('assignments', 'exams', 'progress', 'study_plans', 'ai', 'payments', 'practice'));
    """,
)

_DOWNGRADE_STATEMENTS: tuple[str, ...] = (
    # 1. Clean up any notifications with category='practice' before reverting constraint
    """
    DELETE FROM notifications WHERE category = 'practice';
    """,
    """
    ALTER TABLE notifications
        DROP CONSTRAINT IF EXISTS ck_notifications_category;
    """,
    """
    ALTER TABLE notifications
        ADD CONSTRAINT ck_notifications_category
        CHECK (category IN ('assignments', 'exams', 'progress', 'study_plans', 'ai', 'payments'));
    """,
    # 2. Revert practice_attempts status check constraint (map 'grading' and 'grading_failed' to 'failed')
    """
    UPDATE practice_attempts SET status = 'failed' WHERE status IN ('grading', 'grading_failed');
    """,
    """
    ALTER TABLE practice_attempts
        DROP CONSTRAINT IF EXISTS ck_practice_attempts_status;
    """,
    """
    ALTER TABLE practice_attempts
        ADD CONSTRAINT ck_practice_attempts_status
        CHECK (status IN ('in_progress', 'submitted', 'graded', 'failed'));
    """,
)


def upgrade() -> None:
    """Apply schema modifications in order."""
    for stmt in _UPGRADE_STATEMENTS:
        op.execute(stmt)


def downgrade() -> None:
    """Revert schema modifications in reverse order."""
    for stmt in _DOWNGRADE_STATEMENTS:
        op.execute(stmt)

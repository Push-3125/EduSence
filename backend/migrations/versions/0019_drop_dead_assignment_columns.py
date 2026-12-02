"""Drop dead assignments_total / assignments_completed columns from course_progress and clean notification category.

Revision ID: 0019_drop_dead_assignment_cols
Revises: 0018_pro_99k_pricing_quotas
Create Date: 2026-12-02 17:48:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019_drop_dead_assignment_cols"
down_revision: str | None = "0018_pro_99k_pricing_quotas"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Update course_progress check constraint and drop legacy assignment columns
    op.drop_constraint("ck_course_progress_counts", "course_progress", type_="check")
    op.drop_column("course_progress", "assignments_total")
    op.drop_column("course_progress", "assignments_completed")
    op.create_check_constraint(
        "ck_course_progress_counts",
        "course_progress",
        "study_items_total >= 0 AND study_items_completed >= 0 "
        "AND study_items_completed <= study_items_total",
    )

    # 2. Migrate any legacy notification rows and narrow ck_notifications_category
    op.execute(
        "UPDATE notifications SET category = 'progress' WHERE category = 'assignments'"
    )
    op.drop_constraint("ck_notifications_category", "notifications", type_="check")
    op.create_check_constraint(
        "ck_notifications_category",
        "notifications",
        "category IN ('exams', 'progress', 'study_plans', 'ai', 'payments', 'practice')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_notifications_category", "notifications", type_="check")
    op.create_check_constraint(
        "ck_notifications_category",
        "notifications",
        "category IN ('assignments', 'exams', 'progress', 'study_plans', 'ai', 'payments', 'practice')",
    )

    op.drop_constraint("ck_course_progress_counts", "course_progress", type_="check")
    op.add_column(
        "course_progress",
        sa.Column(
            "assignments_total",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "course_progress",
        sa.Column(
            "assignments_completed",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.create_check_constraint(
        "ck_course_progress_counts",
        "course_progress",
        "assignments_total >= 0 AND assignments_completed >= 0 "
        "AND study_items_total >= 0 AND study_items_completed >= 0 "
        "AND assignments_completed <= assignments_total "
        "AND study_items_completed <= study_items_total",
    )

"""Add cluster_summary JSONB column to course_summaries for isolated 3-tab YC 4 persistence.

Revision ID: 0018_course_summary_cluster
Revises: 0017_yc2_3_6_7_8_9_11_upgrade
Create Date: 2026-11-28 12:15:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0018_course_summary_cluster"
down_revision: str | None = "0017_yc2_3_6_7_8_9_11_upgrade"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "course_summaries",
        sa.Column(
            "cluster_summary",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("course_summaries", "cluster_summary")

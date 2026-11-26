"""Add AI confidence logging columns and constraints across telemetry and domain tables.

Revision ID: 0017_ai_confidence_logging
Revises: 0016_progress_summaries
Create Date: 2026-11-26 09:05:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0017_ai_confidence_logging"
down_revision: str | None = "0016_progress_summaries"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CONFIDENCE_TABLES_FULL = (
    "ai_usage_logs",
    "ai_messages",
    "course_chapters",
    "document_summaries",
    "question_banks",
)


def _add_confidence_columns(table_name: str, *, add_score: bool = True) -> None:
    if add_score:
        op.add_column(
            table_name,
            sa.Column("confidence_score", sa.Float(), nullable=True),
        )
    op.add_column(
        table_name,
        sa.Column("confidence_level", sa.String(length=10), nullable=True),
    )
    op.add_column(
        table_name,
        sa.Column(
            "confidence_breakdown",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )
    op.create_check_constraint(
        f"ck_{table_name}_confidence_score",
        table_name,
        "confidence_score IS NULL OR (confidence_score >= 0 AND confidence_score <= 1)",
    )
    op.create_check_constraint(
        f"ck_{table_name}_confidence_level",
        table_name,
        "confidence_level IS NULL OR confidence_level IN ('high', 'medium', 'low')",
    )


def _drop_confidence_columns(table_name: str, *, drop_score: bool = True) -> None:
    op.drop_constraint(
        f"ck_{table_name}_confidence_level",
        table_name,
        type_="check",
    )
    op.drop_constraint(
        f"ck_{table_name}_confidence_score",
        table_name,
        type_="check",
    )
    op.drop_column(table_name, "confidence_breakdown")
    op.drop_column(table_name, "confidence_level")
    if drop_score:
        op.drop_column(table_name, "confidence_score")


def upgrade() -> None:
    # 1. Extend ai_usage_logs.request_status to support 'refused_low_retrieval'
    op.execute(
        "ALTER TABLE ai_usage_logs DROP CONSTRAINT IF EXISTS ck_ai_usage_logs_status;"
    )
    op.alter_column(
        "ai_usage_logs",
        "request_status",
        existing_type=sa.String(length=20),
        type_=sa.String(length=30),
        existing_nullable=False,
    )
    op.create_check_constraint(
        "ck_ai_usage_logs_status",
        "ai_usage_logs",
        "request_status IN ('success', 'failed', 'timeout', 'rejected', 'refused_low_retrieval')",
    )

    # 2. Add confidence_score, confidence_level, confidence_breakdown to full target tables
    for table_name in _CONFIDENCE_TABLES_FULL:
        _add_confidence_columns(table_name, add_score=True)

    op.create_index(
        "idx_ai_usage_logs_feature_conf_created",
        "ai_usage_logs",
        ["feature", "confidence_level", sa.text("created_at DESC")],
    )

    # 3. Extend practice_answer_results (confidence_score column already exists from 0014)
    op.execute(
        "UPDATE practice_answer_results "
        "SET confidence_score = GREATEST(0.0, LEAST(1.0, confidence_score)) "
        "WHERE confidence_score IS NOT NULL;"
    )
    _add_confidence_columns("practice_answer_results", add_score=False)


def downgrade() -> None:
    _drop_confidence_columns("practice_answer_results", drop_score=False)

    op.drop_index(
        "idx_ai_usage_logs_feature_conf_created",
        table_name="ai_usage_logs",
    )
    for table_name in reversed(_CONFIDENCE_TABLES_FULL):
        _drop_confidence_columns(table_name, drop_score=True)

    op.execute(
        "UPDATE ai_usage_logs SET request_status = 'rejected' "
        "WHERE request_status = 'refused_low_retrieval';"
    )
    op.execute(
        "ALTER TABLE ai_usage_logs DROP CONSTRAINT IF EXISTS ck_ai_usage_logs_status;"
    )
    op.alter_column(
        "ai_usage_logs",
        "request_status",
        existing_type=sa.String(length=30),
        type_=sa.String(length=20),
        existing_nullable=False,
    )
    op.create_check_constraint(
        "ck_ai_usage_logs_status",
        "ai_usage_logs",
        "request_status IN ('success', 'failed', 'timeout', 'rejected')",
    )

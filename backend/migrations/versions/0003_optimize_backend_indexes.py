"""Add composite and functional PostgreSQL indexes for hot query paths.

Revision ID: 0003_optimize_backend_indexes
Revises: 0002_sepay_payment_status
Create Date: 2026-11-01 19:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003_optimize_backend_indexes"
down_revision: str | None = "0002_sepay_payment_status"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_INDEX_STATEMENTS: tuple[tuple[str, str], ...] = (
    (
        "idx_users_email_lower",
        "CREATE INDEX IF NOT EXISTS idx_users_email_lower ON users (LOWER(email));",
    ),
    (
        "idx_users_active_created",
        "CREATE INDEX IF NOT EXISTS idx_users_active_created ON users (is_active, created_at DESC);",
    ),
    (
        "idx_courses_user_status_created",
        "CREATE INDEX IF NOT EXISTS idx_courses_user_status_created ON courses (user_id, status, created_at DESC);",
    ),
    (
        "idx_study_plan_items_course_status",
        "CREATE INDEX IF NOT EXISTS idx_study_plan_items_course_status ON study_plan_items (course_id, status);",
    ),
    (
        "idx_ai_conversations_user_updated",
        "CREATE INDEX IF NOT EXISTS idx_ai_conversations_user_updated ON ai_conversations (user_id, updated_at DESC);",
    ),
    (
        "idx_documents_user_created",
        "CREATE INDEX IF NOT EXISTS idx_documents_user_created ON documents (user_id, created_at DESC);",
    ),
    (
        "idx_document_tags_user_tag",
        "CREATE INDEX IF NOT EXISTS idx_document_tags_user_tag ON document_tags (user_id, tag_id);",
    ),
    (
        "idx_practice_attempts_user_bank_status",
        "CREATE INDEX IF NOT EXISTS idx_practice_attempts_user_bank_status ON practice_attempts (user_id, question_bank_id, status, created_at DESC);",
    ),
    (
        "idx_ai_usage_logs_created_status",
        "CREATE INDEX IF NOT EXISTS idx_ai_usage_logs_created_status ON ai_usage_logs (created_at DESC, request_status);",
    ),
    (
        "idx_ai_usage_logs_status_created",
        "CREATE INDEX IF NOT EXISTS idx_ai_usage_logs_status_created ON ai_usage_logs (request_status, created_at DESC);",
    ),
    (
        "idx_audit_security_events_severity_created",
        "CREATE INDEX IF NOT EXISTS idx_audit_security_events_severity_created ON audit_security_events (severity, created_at DESC);",
    ),
    (
        "idx_audit_security_events_type_created",
        "CREATE INDEX IF NOT EXISTS idx_audit_security_events_type_created ON audit_security_events (event_type, created_at DESC);",
    ),
)


def upgrade() -> None:
    """Create composite and functional B-tree indexes for hot lookup and pagination paths."""
    for _, create_sql in _INDEX_STATEMENTS:
        op.execute(create_sql)


def downgrade() -> None:
    """Drop all indexes introduced in 0003_optimize_backend_indexes."""
    for index_name, _ in reversed(_INDEX_STATEMENTS):
        op.execute(f"DROP INDEX IF EXISTS {index_name};")

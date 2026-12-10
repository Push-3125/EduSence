"""Add lexical GIN index, hot-path B-tree indexes, and drop redundant indexes (P5.2 [H13][M6]).

Revision ID: 0022_add_search_hotpath_indexes
Revises: 0021_add_doc_embedding_meta
Create Date: 2026-12-10 21:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0022_add_search_hotpath_indexes"
down_revision: str | None = "0021_add_doc_embedding_meta"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Create/drop indexes CONCURRENTLY outside an open transaction block to avoid table write locks.
    with op.get_context().autocommit_block():
        # 1. GIN expression index matching literal to_tsvector('simple'::regconfig, content) in chunk_repo.py
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_document_chunks_content_gin "
            "ON document_chunks USING gin (to_tsvector('simple'::regconfig, content))"
        )

        # 2. Hot-path B-tree indexes
        op.execute(
            "CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS uq_payment_transactions_reference_code "
            "ON payment_transactions (reference_code) WHERE reference_code IS NOT NULL"
        )
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_payment_transactions_subscription_id "
            "ON payment_transactions (subscription_id)"
        )
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_course_chapters_source_document_id "
            "ON course_chapters (source_document_id)"
        )
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_ai_conversations_user_course_updated "
            "ON ai_conversations (user_id, course_id, updated_at DESC)"
        )
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_question_banks_document_id "
            "ON question_banks (document_id)"
        )

        # 3. Drop provably redundant non-unique/non-constraint indexes:
        #    - idx_document_chunks_document_id is a strict leftmost prefix of uq_document_chunks_index (document_id, chunk_index)
        #    - idx_user_weakness_lookup duplicates exact columns of uq_user_weakness_scope (user_id, course_id, chapter_id, clo_id)
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_document_chunks_document_id")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_user_weakness_lookup")


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_user_weakness_lookup "
            "ON user_weakness_profiles (user_id, course_id, chapter_id, clo_id)"
        )
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_document_chunks_document_id "
            "ON document_chunks (document_id)"
        )
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_question_banks_document_id")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_ai_conversations_user_course_updated")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_course_chapters_source_document_id")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_payment_transactions_subscription_id")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS uq_payment_transactions_reference_code")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_document_chunks_content_gin")

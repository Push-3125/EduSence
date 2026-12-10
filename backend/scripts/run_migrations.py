"""Safe Alembic migration entrypoint with legacy branch revision reconciliation.

Handles two startup paths cleanly:
1. Fresh DB or synced repo lineage (0001..0020): runs `alembic upgrade head` directly.
2. Existing teammate DB stuck on an orphaned pre-consolidation revision
   (e.g. `0019_question_clo_synonyms`, `0018_course_summary_cluster_payload`,
   `0017_yc2_3_6_7_8_9_11_upgrade`, `0016_course_summary_sessions`,
   `0015_summary_edit_scope_and_clos`):
   idempotently reconciles all schema objects from `0015_edusense_yc1_13_upgrade`
   without deleting existing rows or 384-dim vectors, repoints `alembic_version`
   to the matching canonical revision, and executes `alembic upgrade head`.
"""

from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import sys
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("edusense.migration")

BACKEND_DIR = Path(__file__).resolve().parent.parent
CANONICAL_0015 = "0015_edusense_yc1_13_upgrade"
CANONICAL_0019 = "0019_drop_dead_assignment_cols"
CANONICAL_0020 = "0020_add_user_ai_data_consent"

# Idempotent DDL mirroring 0015_edusense_yc1_13_upgrade.py (never drops user data).
_RECONCILE_0015_DDL: tuple[str, ...] = (
    # 1. Summary editing, scope mode & CLO columns
    "ALTER TABLE document_summaries ADD COLUMN IF NOT EXISTS is_edited BOOLEAN NOT NULL DEFAULT false",
    "ALTER TABLE document_summaries ADD COLUMN IF NOT EXISTS clo_ids JSONB NOT NULL DEFAULT '[]'::jsonb",
    "ALTER TABLE document_summaries ADD COLUMN IF NOT EXISTS summary_scope_mode VARCHAR(30) NOT NULL DEFAULT 'document_outline'",  # noqa: E501
    "ALTER TABLE document_summaries DROP CONSTRAINT IF EXISTS ck_document_summaries_scope_mode",
    "ALTER TABLE document_summaries ADD CONSTRAINT ck_document_summaries_scope_mode "
    "CHECK (summary_scope_mode IN ('chapter_current', 'chapter_cluster', 'document_outline'))",
    "ALTER TABLE course_summaries ADD COLUMN IF NOT EXISTS is_edited BOOLEAN NOT NULL DEFAULT false",
    "ALTER TABLE course_summaries ADD COLUMN IF NOT EXISTS clo_ids JSONB NOT NULL DEFAULT '[]'::jsonb",
    "ALTER TABLE course_summaries ADD COLUMN IF NOT EXISTS summary_scope_mode VARCHAR(30) NOT NULL DEFAULT 'document_outline'",  # noqa: E501
    "ALTER TABLE course_summaries DROP CONSTRAINT IF EXISTS ck_course_summaries_scope_mode",
    "ALTER TABLE course_summaries ADD CONSTRAINT ck_course_summaries_scope_mode "
    "CHECK (summary_scope_mode IN ('chapter_current', 'chapter_cluster', 'document_outline'))",
    "ALTER TABLE course_chapters ADD COLUMN IF NOT EXISTS is_edited BOOLEAN NOT NULL DEFAULT false",
    "ALTER TABLE course_chapters ADD COLUMN IF NOT EXISTS clo_ids JSONB NOT NULL DEFAULT '[]'::jsonb",
    "ALTER TABLE course_chapters ADD COLUMN IF NOT EXISTS summary_scope_mode VARCHAR(30) NOT NULL DEFAULT 'chapter_current'",  # noqa: E501
    "ALTER TABLE course_chapters DROP CONSTRAINT IF EXISTS ck_course_chapters_scope_mode",
    "ALTER TABLE course_chapters ADD CONSTRAINT ck_course_chapters_scope_mode "
    "CHECK (summary_scope_mode IN ('chapter_current', 'chapter_cluster', 'document_outline'))",
    "ALTER TABLE questions ADD COLUMN IF NOT EXISTS clo_ids JSONB NOT NULL DEFAULT '[]'::jsonb",
    "ALTER TABLE questions ADD COLUMN IF NOT EXISTS accepted_synonyms JSONB NOT NULL DEFAULT '[]'::jsonb",
    # 2. CLO tables
    """
    CREATE TABLE IF NOT EXISTS course_clos (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        course_id UUID NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
        user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        code VARCHAR(50) NOT NULL,
        description TEXT NOT NULL,
        source VARCHAR(30) NOT NULL DEFAULT 'manual',
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        CONSTRAINT uq_course_clos_course_code UNIQUE (course_id, code),
        CONSTRAINT ck_course_clos_source CHECK (source IN ('manual', 'syllabus_ai'))
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_course_clos_course_id ON course_clos (course_id)",
    "CREATE INDEX IF NOT EXISTS idx_course_clos_user_course ON course_clos (user_id, course_id)",
    """
    CREATE TABLE IF NOT EXISTS chapter_clo_mappings (
        chapter_id UUID NOT NULL REFERENCES course_chapters(id) ON DELETE CASCADE,
        clo_id UUID NOT NULL REFERENCES course_clos(id) ON DELETE CASCADE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        PRIMARY KEY (chapter_id, clo_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_chapter_clo_mappings_clo_id ON chapter_clo_mappings (clo_id)",
    "CREATE INDEX IF NOT EXISTS idx_chapter_clo_mappings_chapter_id ON chapter_clo_mappings (chapter_id)",
    # 3. Map-Reduce checkpoints table
    """
    CREATE TABLE IF NOT EXISTS batch_job_checkpoints (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        job_id UUID NOT NULL REFERENCES background_jobs(id) ON DELETE CASCADE,
        batch_index INTEGER NOT NULL,
        total_batches INTEGER NOT NULL,
        status VARCHAR(20) NOT NULL DEFAULT 'pending',
        partial_result JSONB NULL,
        error_message TEXT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        CONSTRAINT uq_batch_checkpoint_job_idx UNIQUE (job_id, batch_index),
        CONSTRAINT ck_batch_job_checkpoints_status CHECK (status IN ('pending', 'processing', 'completed', 'failed')),
        CONSTRAINT ck_batch_job_checkpoints_bounds CHECK (batch_index >= 0 AND total_batches > 0)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_batch_job_checkpoints_job_id ON batch_job_checkpoints (job_id)",
    # 4. Confidence & failover telemetry columns + pending_regrade
    "ALTER TABLE ai_usage_logs ADD COLUMN IF NOT EXISTS confidence_score DOUBLE PRECISION NULL",
    "ALTER TABLE ai_usage_logs ADD COLUMN IF NOT EXISTS confidence_level VARCHAR(20) NULL",
    "ALTER TABLE ai_usage_logs ADD COLUMN IF NOT EXISTS confidence_breakdown JSONB NULL",
    "ALTER TABLE ai_usage_logs ADD COLUMN IF NOT EXISTS provider_used VARCHAR(50) NULL",
    "ALTER TABLE ai_usage_logs ADD COLUMN IF NOT EXISTS fallback_reason VARCHAR(50) NULL",
    "ALTER TABLE ai_messages ADD COLUMN IF NOT EXISTS confidence_score DOUBLE PRECISION NULL",
    "ALTER TABLE ai_messages ADD COLUMN IF NOT EXISTS confidence_level VARCHAR(20) NULL",
    "ALTER TABLE ai_messages ADD COLUMN IF NOT EXISTS confidence_breakdown JSONB NULL",
    "ALTER TABLE ai_messages ADD COLUMN IF NOT EXISTS gate_decision VARCHAR(30) NULL",
    "ALTER TABLE practice_answer_results ADD COLUMN IF NOT EXISTS confidence_level VARCHAR(20) NULL",
    "ALTER TABLE practice_answer_results ADD COLUMN IF NOT EXISTS confidence_breakdown JSONB NULL",
    "ALTER TABLE practice_answer_results ADD COLUMN IF NOT EXISTS grading_tier VARCHAR(30) NULL",
    "ALTER TABLE practice_answer_results ADD COLUMN IF NOT EXISTS semantic_similarity DOUBLE PRECISION NULL",
    "ALTER TABLE practice_attempts DROP CONSTRAINT IF EXISTS ck_practice_attempts_status",
    "ALTER TABLE practice_attempts ADD CONSTRAINT ck_practice_attempts_status "
    "CHECK (status IN ('in_progress', 'submitted', 'grading', 'graded', 'failed', 'grading_failed', 'pending_regrade'))",  # noqa: E501
    # 5. Courses final exam prompt & weakness profiles
    "ALTER TABLE courses ADD COLUMN IF NOT EXISTS final_exam_prompted_at TIMESTAMPTZ NULL",
    """
    CREATE TABLE IF NOT EXISTS user_weakness_profiles (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        course_id UUID NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
        chapter_id UUID NULL REFERENCES course_chapters(id) ON DELETE CASCADE,
        clo_id UUID NULL REFERENCES course_clos(id) ON DELETE CASCADE,
        topic_name VARCHAR(255) NULL,
        weighted_score DOUBLE PRECISION NOT NULL DEFAULT 0.0,
        questions_answered INTEGER NOT NULL DEFAULT 0,
        is_weak BOOLEAN NOT NULL DEFAULT false,
        last_attempt_at TIMESTAMPTZ NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        CONSTRAINT ck_user_weakness_score_bounds CHECK (weighted_score >= 0.0 AND weighted_score <= 1.0),
        CONSTRAINT ck_user_weakness_questions_answered CHECK (questions_answered >= 0)
    )
    """,
    """
    DO $$
    BEGIN
        IF NOT EXISTS (
            SELECT 1 FROM pg_constraint WHERE conname = 'uq_user_weakness_scope'
        ) THEN
            ALTER TABLE user_weakness_profiles
                ADD CONSTRAINT uq_user_weakness_scope
                UNIQUE NULLS NOT DISTINCT (user_id, course_id, chapter_id, clo_id);
        END IF;
    END $$;
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_weakness_user_course_weak "
    "ON user_weakness_profiles (user_id, course_id, is_weak)",
    "CREATE INDEX IF NOT EXISTS idx_user_weakness_lookup "
    "ON user_weakness_profiles (user_id, course_id, chapter_id, clo_id)",
)


def load_known_revisions(alembic_ini: Path | None = None) -> set[str]:
    """Return all Alembic revision IDs present in backend/migrations/versions."""
    ini_path = alembic_ini or (BACKEND_DIR / "alembic.ini")
    cfg = Config(str(ini_path))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    script = ScriptDirectory.from_config(cfg)
    return {rev.revision for rev in script.walk_revisions()}


async def _column_exists(conn: AsyncConnection, table_name: str, column_name: str) -> bool:
    res = await conn.execute(
        text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = :t AND column_name = :c"
        ),
        {"t": table_name, "c": column_name},
    )
    return res.scalar() is not None


async def _ensure_vector_384(
    conn: AsyncConnection,
    table_name: str,
    column_name: str,
    index_name: str,
    *,
    drop_not_null: bool = False,
) -> None:
    """Convert pgvector column to vector(384) ONLY when not already vector(384)."""
    res = await conn.execute(
        text(
            "SELECT format_type(a.atttypid, a.atttypmod) "
            "FROM pg_attribute a "
            "JOIN pg_class c ON c.oid = a.attrelid "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND c.relname = :t AND a.attname = :c AND a.attnum > 0"
        ),
        {"t": table_name, "c": column_name},
    )
    current_type = res.scalar()
    if drop_not_null:
        await conn.execute(text(f"ALTER TABLE {table_name} ALTER COLUMN {column_name} DROP NOT NULL"))
    if current_type != "vector(384)":
        logger.warning(
            "Migrating %s.%s from %s to vector(384) during legacy revision reconciliation.",
            table_name,
            column_name,
            current_type,
        )
        await conn.execute(text(f"DROP INDEX IF EXISTS {index_name}"))
        await conn.execute(
            text(f"ALTER TABLE {table_name} ALTER COLUMN {column_name} TYPE vector(384) USING NULL")
        )
    await conn.execute(
        text(
            f"CREATE INDEX IF NOT EXISTS {index_name} "
            f"ON {table_name} USING hnsw ({column_name} vector_cosine_ops) "
            f"WITH (m = 16, ef_construction = 64)"
        )
    )


async def reconcile_orphaned_revision(database_url: str, known_revisions: set[str]) -> str | None:
    """Detect and safely reconcile an orphaned legacy Alembic revision in PostgreSQL.

    Returns the canonical revision written to `alembic_version`, or None if no change was needed.
    """
    async_url = database_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    engine = create_async_engine(async_url, future=True)
    try:
        async with engine.begin() as conn:
            has_table = (
                await conn.execute(text("SELECT to_regclass('public.alembic_version')"))
            ).scalar()
            if has_table is None:
                logger.info("Fresh database detected (no alembic_version table).")
                return None

            rows = (await conn.execute(text("SELECT version_num FROM alembic_version"))).scalars().all()
            if not rows:
                logger.info("Empty alembic_version table detected.")
                return None

            unknown = [rev for rev in rows if rev not in known_revisions]
            if not unknown:
                logger.info("Alembic revision(s) %s are valid in current source tree.", rows)
                return None

            logger.warning(
                "Orphaned legacy Alembic revision(s) detected in DB: %s. "
                "Reconciling schema idempotently to canonical lineage without dropping user data.",
                unknown,
            )

            for stmt in _RECONCILE_0015_DDL:
                await conn.execute(text(stmt))

            await _ensure_vector_384(
                conn,
                "document_chunks",
                "embedding",
                "idx_document_chunks_embedding_hnsw",
                drop_not_null=True,
            )
            await _ensure_vector_384(
                conn,
                "questions",
                "question_embedding",
                "idx_questions_embedding_hnsw",
            )

            has_dead_assign_col = await _column_exists(conn, "course_progress", "assignments_total")
            has_ai_consent_col = await _column_exists(conn, "users", "ai_data_consent")

            if has_dead_assign_col:
                target_rev = CANONICAL_0015
            elif not has_ai_consent_col:
                target_rev = CANONICAL_0019
            else:
                target_rev = CANONICAL_0020

            await conn.execute(text("DELETE FROM alembic_version"))
            await conn.execute(
                text("INSERT INTO alembic_version (version_num) VALUES (:rev)"),
                {"rev": target_rev},
            )
            logger.info(
                "Repointed alembic_version from %s -> %s; handing off to `alembic upgrade head`.",
                unknown,
                target_rev,
            )
            return target_rev
    finally:
        await engine.dispose()


async def verify_concurrent_indexes_valid(database_url: str) -> list[str]:
    """Fail loudly if PostgreSQL has any INVALID index left behind by a failed CONCURRENTLY build (R-12)."""
    async_url = database_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    engine = create_async_engine(async_url, future=True)
    try:
        async with engine.connect() as conn:
            rows = (
                await conn.execute(
                    text(
                        "SELECT c.relname "
                        "FROM pg_index i "
                        "JOIN pg_class c ON c.oid = i.indexrelid "
                        "JOIN pg_namespace n ON n.oid = c.relnamespace "
                        "WHERE n.nspname = 'public' AND NOT i.indisvalid "
                        "ORDER BY c.relname"
                    )
                )
            ).scalars().all()
            invalid_indexes = [str(r) for r in rows]
            if invalid_indexes:
                raise RuntimeError(
                    "Invalid PostgreSQL index(es) detected after migration (likely failed CONCURRENTLY build): "
                    f"{invalid_indexes}. Resolve duplicate data, DROP INDEX CONCURRENTLY, and re-run migration."
                )
            return invalid_indexes
    finally:
        await engine.dispose()


def main() -> int:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        from app.core.config import settings

        database_url = settings.database_url

    known_revisions = load_known_revisions()
    asyncio.run(reconcile_orphaned_revision(database_url, known_revisions))

    logger.info("Running `alembic upgrade head`...")
    proc = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(BACKEND_DIR),
        check=False,
    )
    if proc.returncode != 0:
        return proc.returncode

    asyncio.run(verify_concurrent_indexes_valid(database_url))

    # Run idempotent demo seed once after migrations (never in API worker lifespan).
    try:
        if str(BACKEND_DIR) not in sys.path:
            sys.path.insert(0, str(BACKEND_DIR))
        from app.core.seed_demo import run_demo_seed

        seed_result = asyncio.run(run_demo_seed())
        logger.info("Post-migration demo seed result: %s", seed_result.get("status"))
    except Exception as seed_err:
        logger.warning("Post-migration demo seed skipped due to error: %s", seed_err)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

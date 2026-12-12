"""Tests for Alembic migration 0023 (expand schema & ORM models for chapter decoupling)."""

from __future__ import annotations

import asyncio
import os
import socket
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.models import ChapterMatchSuggestion, Course, CourseChapter, CourseSummary, Document, QuestionBank

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _resolve_test_db_url() -> str | None:
    env_url = os.environ.get("TEST_DATABASE_URL")
    if env_url:
        return env_url
    try:
        socket.gethostbyname("postgres")
        return "postgresql+asyncpg://edusense:edusense_dev_password@postgres:5432/edusense_test"
    except OSError:
        return None


def test_alembic_has_single_head_0023_and_orm_fields_declared() -> None:
    """Verify linear Alembic head at 0023 and ORM model column declarations (zero behavior change)."""
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    script = ScriptDirectory.from_config(cfg)
    heads = script.get_heads()
    assert heads == ["0024_generating_started_at"]

    rev_0024 = script.get_revision("0024_generating_started_at")
    assert rev_0024 is not None
    assert rev_0024.down_revision == "0023_chapter_decoupling_expand"

    rev = script.get_revision("0023_chapter_decoupling_expand")
    assert rev is not None
    assert rev.down_revision == "0022_add_search_hotpath_indexes"

    for col in ("chapter_structure_version", "final_exam_unlocked_at"):
        assert hasattr(Course, col)
    for col in ("based_on_structure_version", "summary_generation_seq"):
        assert hasattr(CourseSummary, col)
    for col in (
        "origin_mode",
        "content_version",
        "summary_based_on_version",
        "summary_generation_seq",
        "generating_started_at",
    ):
        assert hasattr(CourseChapter, col)
    assert hasattr(QuestionBank, "chapter_id")
    assert hasattr(Document, "target_chapter_id")
    assert hasattr(Document, "chapters_processed_at")
    assert ChapterMatchSuggestion.__tablename__ == "chapter_match_suggestions"


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_postgres_migration_0023_schema_and_safe_downgrade(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify 0023 columns/FKs/indexes, syllabus_outline guard on downgrade, and clean 0022 roundtrip."""
    db_url = _resolve_test_db_url()
    if not db_url:
        if os.environ.get("REQUIRE_POSTGRES_TESTS") == "1":
            pytest.fail("REQUIRE_POSTGRES_TESTS=1 but PostgreSQL test database URL is unavailable")
        pytest.skip("PostgreSQL test database unavailable")

    monkeypatch.setenv("DATABASE_URL", db_url)
    engine = create_async_engine(db_url, pool_pre_ping=True)

    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    chapter_id = uuid.uuid4()

    try:
        async with engine.begin() as conn:
            ver = (await conn.execute(text("SELECT version_num FROM alembic_version"))).scalar_one()
            assert ver == "0024_generating_started_at"

            cols = (
                await conn.execute(
                    text(
                        """
                        SELECT table_name, column_name
                        FROM information_schema.columns
                        WHERE table_schema = 'public'
                          AND (
                            (table_name = 'courses' AND column_name IN (
                              'chapter_structure_version', 'final_exam_unlocked_at'
                            ))
                            OR (table_name = 'course_summaries' AND column_name IN (
                              'based_on_structure_version', 'summary_generation_seq'
                            ))
                            OR (table_name = 'course_chapters' AND column_name IN (
                              'origin_mode', 'content_version',
                              'summary_based_on_version', 'summary_generation_seq',
                              'generating_started_at'
                            ))
                            OR (table_name = 'question_banks' AND column_name = 'chapter_id')
                            OR (table_name = 'documents' AND column_name IN (
                              'target_chapter_id', 'chapters_processed_at'
                            ))
                          )
                        """
                    )
                )
            ).all()
            expected_cols = {
                ("courses", "chapter_structure_version"),
                ("courses", "final_exam_unlocked_at"),
                ("course_summaries", "based_on_structure_version"),
                ("course_summaries", "summary_generation_seq"),
                ("course_chapters", "origin_mode"),
                ("course_chapters", "content_version"),
                ("course_chapters", "summary_based_on_version"),
                ("course_chapters", "summary_generation_seq"),
                ("course_chapters", "generating_started_at"),
                ("question_banks", "chapter_id"),
                ("documents", "target_chapter_id"),
                ("documents", "chapters_processed_at"),
            }
            assert {(r[0], r[1]) for r in cols} == expected_cols

            table_exists = (
                await conn.execute(text("SELECT to_regclass('public.chapter_match_suggestions')"))
            ).scalar_one()
            assert table_exists is not None

            # Insert a syllabus_outline chapter and confirm downgrade blocks instead of fabricating lecture_1to1
            await conn.execute(
                text(
                    """
                    INSERT INTO users (id, email, password_hash, is_active, is_email_verified, current_plan_code)
                    VALUES (:uid, :email, 'hash', true, true, 'free')
                    """
                ),
                {"uid": user_id, "email": f"mig0023_{user_id.hex[:8]}@edusense.test"},
            )
            await conn.execute(
                text(
                    """
                    INSERT INTO courses (id, user_id, name, status)
                    VALUES (:cid, :uid, 'Test Migration 0023', 'active')
                    """
                ),
                {"cid": course_id, "uid": user_id},
            )
            await conn.execute(
                text(
                    """
                    INSERT INTO course_chapters (
                      id, course_id, user_id, chapter_index, title, source_mode, origin_mode, status
                    )
                    VALUES (
                      :chid, :cid, :uid, 1, 'Chuong 1: Mo dau', 'syllabus_outline', 'syllabus_outline', 'pending'
                    )
                    """
                ),
                {"chid": chapter_id, "cid": course_id, "uid": user_id},
            )

        res_blocked = await _run_alembic(db_url, "downgrade", "0022_add_search_hotpath_indexes")
        assert res_blocked.returncode != 0
        assert "Cannot safely downgrade 0023" in (res_blocked.stderr + res_blocked.stdout)

        async with engine.begin() as conn:
            await conn.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": user_id})

        res_down = await _run_alembic(db_url, "downgrade", "0022_add_search_hotpath_indexes")
        assert res_down.returncode == 0, res_down.stderr
        async with engine.begin() as conn:
            ver_down = (await conn.execute(text("SELECT version_num FROM alembic_version"))).scalar_one()
            assert ver_down == "0022_add_search_hotpath_indexes"

        res_up = await _run_alembic(db_url, "upgrade", "head")
        assert res_up.returncode == 0, res_up.stderr
        async with engine.begin() as conn:
            ver_up = (await conn.execute(text("SELECT version_num FROM alembic_version"))).scalar_one()
            assert ver_up == "0024_generating_started_at"
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": user_id})
            ver_now = (await conn.execute(text("SELECT version_num FROM alembic_version"))).scalar_one()
        if ver_now != "0024_generating_started_at":
            await _run_alembic(db_url, "upgrade", "head")
        await engine.dispose()


async def _run_alembic(db_url: str, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "DATABASE_URL": db_url}
    return await asyncio.to_thread(
        subprocess.run,
        [sys.executable, "-m", "alembic", *args],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _require_db_url() -> str:
    db_url = _resolve_test_db_url()
    if not db_url:
        if os.environ.get("REQUIRE_POSTGRES_TESTS") == "1":
            pytest.fail("REQUIRE_POSTGRES_TESTS=1 but PostgreSQL test database URL is unavailable")
        pytest.skip("PostgreSQL test database unavailable")
    return db_url


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_postgres_0022_legacy_insert_and_pending_suggestions() -> None:
    """Verify 0022-column INSERT works on 0023 (safe rollback) and partial unique index on pending suggestions."""
    db_url = _require_db_url()
    engine = create_async_engine(db_url, pool_pre_ping=True)
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    ch1_id = uuid.uuid4()
    ch2_id = uuid.uuid4()
    sug1_id = uuid.uuid4()
    sug2_id = uuid.uuid4()

    try:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO users (id, email, password_hash, is_active, is_email_verified, current_plan_code) "
                    "VALUES (:uid, :email, 'hash', true, true, 'free')"
                ),
                {"uid": user_id, "email": f"legacy0022_{user_id.hex[:8]}@edusense.test"},
            )
            await conn.execute(
                text("INSERT INTO courses (id, user_id, name, status) VALUES (:cid, :uid, 'Legacy 0022', 'active')"),
                {"cid": course_id, "uid": user_id},
            )
            # Legacy 0022 INSERT: omit origin_mode, content_version, summary_based_on_version, summary_generation_seq
            await conn.execute(
                text(
                    "INSERT INTO course_chapters (id, course_id, user_id, chapter_index, title, source_mode, status) "
                    "VALUES (:chid, :cid, :uid, 1, 'Ch 1 Textbook', 'textbook_toc', 'ready')"
                ),
                {"chid": ch1_id, "cid": course_id, "uid": user_id},
            )
            row = (
                await conn.execute(
                    text(
                        "SELECT origin_mode, content_version, summary_based_on_version, summary_generation_seq "
                        "FROM course_chapters WHERE id = :chid"
                    ),
                    {"chid": ch1_id},
                )
            ).one()
            assert row[0] is None
            assert row[1] == 0
            assert row[2] is None
            assert row[3] == 0

            await conn.execute(
                text(
                    "INSERT INTO course_chapters (id, course_id, user_id, chapter_index, title, source_mode, status) "
                    "VALUES (:chid, :cid, :uid, 2, 'Ch 2 Textbook', 'textbook_toc', 'ready')"
                ),
                {"chid": ch2_id, "cid": course_id, "uid": user_id},
            )
            await conn.execute(
                text(
                    "INSERT INTO chapter_match_suggestions "
                    "(id, course_id, user_id, source_chapter_id, target_chapter_id, similarity_score, status) "
                    "VALUES (:sid, :cid, :uid, :src, :tgt, 0.87, 'pending')"
                ),
                {"sid": sug1_id, "cid": course_id, "uid": user_id, "src": ch1_id, "tgt": ch2_id},
            )

        with pytest.raises(IntegrityError):
            async with engine.begin() as conn:
                await conn.execute(
                    text(
                        "INSERT INTO chapter_match_suggestions "
                        "(id, course_id, user_id, source_chapter_id, target_chapter_id, similarity_score, status) "
                        "VALUES (:sid, :cid, :uid, :src, :tgt, 0.89, 'pending')"
                    ),
                    {"sid": sug2_id, "cid": course_id, "uid": user_id, "src": ch1_id, "tgt": ch2_id},
                )

        async with engine.begin() as conn:
            await conn.execute(
                text("UPDATE chapter_match_suggestions SET status = 'rejected' WHERE id = :sid"),
                {"sid": sug1_id},
            )
            await conn.execute(
                text(
                    "INSERT INTO chapter_match_suggestions "
                    "(id, course_id, user_id, source_chapter_id, target_chapter_id, similarity_score, status) "
                    "VALUES (:sid, :cid, :uid, :src, :tgt, 0.91, 'pending')"
                ),
                {"sid": sug2_id, "cid": course_id, "uid": user_id, "src": ch1_id, "tgt": ch2_id},
            )
            await conn.execute(text("DELETE FROM course_chapters WHERE id = :chid"), {"chid": ch1_id})
            remaining = (
                await conn.execute(
                    text("SELECT COUNT(*) FROM chapter_match_suggestions WHERE course_id = :cid"),
                    {"cid": course_id},
                )
            ).scalar_one()
            assert remaining == 0
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": user_id})
        await engine.dispose()


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_postgres_circular_document_chapter_orm_flush() -> None:
    """Verify simultaneous ORM flush of Document(target_chapter_id) and CourseChapter(source_document) succeeds."""
    db_url = _require_db_url()
    engine = create_async_engine(db_url, pool_pre_ping=True)
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()

    try:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO users (id, email, password_hash, is_active, is_email_verified, current_plan_code) "
                    "VALUES (:uid, :email, 'hash', true, true, 'free')"
                ),
                {"uid": user_id, "email": f"circ_{user_id.hex[:8]}@edusense.test"},
            )
            await conn.execute(
                text("INSERT INTO courses (id, user_id, name, status) VALUES (:cid, :uid, 'Circular FK', 'active')"),
                {"cid": course_id, "uid": user_id},
            )

        async with AsyncSession(engine, expire_on_commit=False) as session:
            doc_id = uuid.uuid4()
            ch_id = uuid.uuid4()
            doc = Document(
                id=doc_id,
                user_id=user_id,
                course_id=course_id,
                title="Lecture 1",
                original_file_name="lecture1.pdf",
                storage_object_key=f"test/{doc_id}.pdf",
                file_type="application/pdf",
                file_size_bytes=128,
                status="pending",
                document_role="lecture",
            )
            ch = CourseChapter(
                id=ch_id,
                course_id=course_id,
                user_id=user_id,
                chapter_index=1,
                title="Ch 1",
                source_document=doc,
                source_mode="lecture_1to1",
                origin_mode="lecture_1to1",
                status="pending",
            )
            doc.target_chapter = ch
            session.add_all([doc, ch])
            await session.flush()
            await session.commit()
            assert doc.target_chapter_id == ch.id
            assert ch.source_document_id == doc.id
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": user_id})
        await engine.dispose()

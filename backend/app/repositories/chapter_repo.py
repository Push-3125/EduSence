"""Course chapter repository and SQLAlchemy model for independent course chapters."""

from __future__ import annotations

import logging
import os
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import delete, event, func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from sqlalchemy.orm import Session, SessionTransaction

from app.core.config import settings
from app.core.database import get_db
from app.core.errors import ChapterLockRequiredError, ChapterLockTimeoutError
from app.models.chapter import CourseChapter

logger = logging.getLogger("edusense.repositories.chapter")

CHAPTER_LOCK_NAMESPACE = 64001
CHAPTER_LOCK_SESSION_INFO_KEY = "chapter_lock_course_ids"


@event.listens_for(Session, "after_transaction_end")
def _clear_chapter_lock_on_transaction_end(
    session: Session,
    transaction: SessionTransaction,
) -> None:
    """Clear active course advisory lock markers when a top-level transaction ends."""
    if transaction.parent is None:
        session.info.pop(CHAPTER_LOCK_SESSION_INFO_KEY, None)


def _is_strict_lock_guard_env() -> bool:
    env_val = (getattr(settings, "app_env", "") or "").strip().lower()
    return (
        env_val in {"test", "testing", "dev", "development", "local"}
        or bool(getattr(settings, "debug", False))
        or "PYTEST_CURRENT_TEST" in os.environ
    )


def assert_course_chapter_lock_held(session: Any, course_id: uuid.UUID | None) -> None:
    """Enforce that course-chapter mutations happen while holding acquire_course_lock()."""
    session_info = getattr(session, "info", None)
    held = session_info.get(CHAPTER_LOCK_SESSION_INFO_KEY) if isinstance(session_info, dict) else None
    if isinstance(held, set) and (course_id in held if course_id is not None else bool(held)):
        return

    msg = (
        f"Course chapter mutation attempted without holding acquire_course_lock("
        f"course_id={course_id})."
    )
    if _is_strict_lock_guard_env():
        raise ChapterLockRequiredError(msg)
    logger.warning(msg)


def effective_origin_mode(chapter: Any) -> str:
    """Return effective origin_mode, falling back to source_mode when origin_mode is NULL."""
    origin = getattr(chapter, "origin_mode", None)
    if origin:
        return str(origin)
    source = getattr(chapter, "source_mode", None)
    return str(source or "lecture_1to1")


class ChapterRepository:
    """Repository handling database operations for CourseChapter model."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def acquire_course_lock(
        self,
        course_id: uuid.UUID,
        *,
        lock_timeout_ms: int | None = None,
    ) -> None:
        """Acquire a transaction-scoped advisory lock serialized by course_id."""
        prev_timeout: str | None = None
        if lock_timeout_ms is not None:
            timeout_ms = int(lock_timeout_ms)
            if timeout_ms <= 0:
                raise ValueError("lock_timeout_ms must be positive.")
            prev_res = await self.session.execute(text("SELECT current_setting('lock_timeout')"))
            prev_timeout = str(prev_res.scalar_one() or "0")
            await self.session.execute(
                text("SELECT set_config('lock_timeout', :val, true)"),
                {"val": f"{timeout_ms}ms"},
            )

        try:
            await self.session.execute(
                text("SELECT pg_advisory_xact_lock(:ns, hashtext(CAST(:cid AS text)))"),
                {"ns": CHAPTER_LOCK_NAMESPACE, "cid": str(course_id)},
            )
        except DBAPIError as exc:
            orig = exc.orig
            sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
            if sqlstate == "55P03":
                raise ChapterLockTimeoutError(
                    f"Không thể khóa cấu trúc chương của môn '{course_id}' trong {lock_timeout_ms}ms; vui lòng thử lại."
                ) from exc
            raise

        if prev_timeout is not None:
            await self.session.execute(
                text("SELECT set_config('lock_timeout', :val, true)"),
                {"val": prev_timeout},
            )

        session_info = getattr(self.session, "info", None)
        if isinstance(session_info, dict):
            held = session_info.get(CHAPTER_LOCK_SESSION_INFO_KEY)
            if not isinstance(held, set):
                held = set()
                session_info[CHAPTER_LOCK_SESSION_INFO_KEY] = held
            held.add(course_id)

        expire_all = getattr(self.session, "expire_all", None)
        if callable(expire_all):
            expire_all()

    async def restore_status_on_abort(
        self,
        *,
        course_id: uuid.UUID,
        chapter_id: uuid.UUID,
        user_id: uuid.UUID,
        previous_status: str,
    ) -> None:
        """Revert 'generating' status in a fresh AsyncSession isolated from cancelled tx."""
        bind = self.session.get_bind()
        if isinstance(bind, Engine):
            async_bind = AsyncEngine(bind)
        else:
            async_bind = AsyncEngine(bind.engine)
        async with AsyncSession(async_bind, expire_on_commit=False) as cleanup_session:
            cleanup_repo = ChapterRepository(cleanup_session)
            await cleanup_repo.acquire_course_lock(course_id, lock_timeout_ms=3000)
            revert_chapter = await cleanup_repo.get_by_course_and_id(
                course_id=course_id, chapter_id=chapter_id, user_id=user_id
            )
            if revert_chapter is not None and revert_chapter.status == "generating":
                await cleanup_repo.update(
                    revert_chapter,
                    status=previous_status,
                    generating_started_at=None,
                )
            await cleanup_session.commit()

    @staticmethod
    def _is_strict_lock_guard_env() -> bool:
        return _is_strict_lock_guard_env()

    def _assert_lock_held(self, course_id: uuid.UUID | None) -> None:
        """Enforce that ChapterRepository mutations happen inside acquire_course_lock()."""
        assert_course_chapter_lock_held(self.session, course_id)

    async def create(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        chapter_index: int,
        title: str,
        source_document_id: uuid.UUID | None = None,
        short_description: str = "",
        detailed_summary: str = "",
        key_topics: list[Any] | None = None,
        key_concepts: list[Any] | None = None,
        start_page: int | None = None,
        end_page: int | None = None,
        start_chunk_index: int | None = None,
        end_chunk_index: int | None = None,
        source_mode: str = "lecture_1to1",
        origin_mode: str | None = None,
        status: str = "ready",
        id: uuid.UUID | None = None,
    ) -> CourseChapter:
        """Create and persist a new course chapter record."""
        self._assert_lock_held(course_id)
        resolved_origin_mode = origin_mode or source_mode
        chapter = CourseChapter(
            id=id or uuid.uuid4(),
            course_id=course_id,
            user_id=user_id,
            source_document_id=source_document_id,
            chapter_index=chapter_index,
            title=title.strip()[:500],
            short_description=short_description,
            detailed_summary=detailed_summary,
            key_topics=key_topics if key_topics is not None else [],
            key_concepts=key_concepts if key_concepts is not None else [],
            start_page=start_page,
            end_page=end_page,
            start_chunk_index=start_chunk_index,
            end_chunk_index=end_chunk_index,
            source_mode=source_mode,
            origin_mode=resolved_origin_mode,
            status=status,
        )
        self.session.add(chapter)
        await self.session.flush()
        return chapter

    async def upsert_chapter(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        chapter_index: int,
        title: str,
        source_document_id: uuid.UUID | None = None,
        short_description: str = "",
        detailed_summary: str = "",
        key_topics: list[Any] | None = None,
        key_concepts: list[Any] | None = None,
        start_page: int | None = None,
        end_page: int | None = None,
        start_chunk_index: int | None = None,
        end_chunk_index: int | None = None,
        source_mode: str = "lecture_1to1",
        origin_mode: str | None = None,
        status: str = "ready",
        is_edited: bool = False,
        clo_ids: list[Any] | None = None,
        summary_scope_mode: str = "chapter_current",
    ) -> CourseChapter:
        """Idempotently insert or update a chapter keyed on (course_id, chapter_index)."""
        self._assert_lock_held(course_id)
        resolved_origin_mode = origin_mode or source_mode
        values = {
            "id": uuid.uuid4(),
            "course_id": course_id,
            "user_id": user_id,
            "source_document_id": source_document_id,
            "chapter_index": chapter_index,
            "title": title.strip()[:500],
            "short_description": short_description,
            "detailed_summary": detailed_summary,
            "key_topics": key_topics if key_topics is not None else [],
            "key_concepts": key_concepts if key_concepts is not None else [],
            "start_page": start_page,
            "end_page": end_page,
            "start_chunk_index": start_chunk_index,
            "end_chunk_index": end_chunk_index,
            "source_mode": source_mode,
            "origin_mode": resolved_origin_mode,
            "status": status,
            "is_edited": is_edited,
            "clo_ids": clo_ids if clo_ids is not None else [],
            "summary_scope_mode": summary_scope_mode,
        }
        insert_stmt = pg_insert(CourseChapter).values(values)
        upsert_stmt = insert_stmt.on_conflict_do_update(
            index_elements=["course_id", "chapter_index"],
            set_={
                "source_document_id": insert_stmt.excluded.source_document_id,
                "title": insert_stmt.excluded.title,
                "short_description": insert_stmt.excluded.short_description,
                "detailed_summary": insert_stmt.excluded.detailed_summary,
                "key_topics": insert_stmt.excluded.key_topics,
                "key_concepts": insert_stmt.excluded.key_concepts,
                "start_page": insert_stmt.excluded.start_page,
                "end_page": insert_stmt.excluded.end_page,
                "start_chunk_index": insert_stmt.excluded.start_chunk_index,
                "end_chunk_index": insert_stmt.excluded.end_chunk_index,
                "source_mode": insert_stmt.excluded.source_mode,
                "origin_mode": func.coalesce(
                    CourseChapter.origin_mode,
                    insert_stmt.excluded.origin_mode,
                ),
                "status": insert_stmt.excluded.status,
                "is_edited": insert_stmt.excluded.is_edited,
                "clo_ids": insert_stmt.excluded.clo_ids,
                "summary_scope_mode": insert_stmt.excluded.summary_scope_mode,
                "updated_at": func.now(),
            },
        ).returning(CourseChapter)
        result = await self.session.execute(
            upsert_stmt,
            execution_options={"populate_existing": True},
        )
        await self.session.flush()
        return result.scalar_one()

    async def get_by_id(
        self,
        chapter_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> CourseChapter | None:
        """Fetch a chapter by primary key enforcing strict tenant isolation."""
        stmt = select(CourseChapter).where(
            CourseChapter.id == chapter_id,
            CourseChapter.user_id == user_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_course_and_id(
        self,
        course_id: uuid.UUID,
        chapter_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> CourseChapter | None:
        """Fetch a chapter belonging to a specific course and user."""
        stmt = select(CourseChapter).where(
            CourseChapter.id == chapter_id,
            CourseChapter.course_id == course_id,
            CourseChapter.user_id == user_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_course_and_index(
        self,
        course_id: uuid.UUID,
        chapter_index: int,
        user_id: uuid.UUID,
    ) -> CourseChapter | None:
        """Fetch a chapter by (course_id, chapter_index) enforcing strict tenant isolation."""
        stmt = select(CourseChapter).where(
            CourseChapter.course_id == course_id,
            CourseChapter.chapter_index == chapter_index,
            CourseChapter.user_id == user_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_course(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        source_document_ids: list[uuid.UUID] | None = None,
    ) -> list[CourseChapter]:
        """List all chapters for a course ordered by chapter_index ASC."""
        if source_document_ids is not None and len(source_document_ids) == 0:
            return []
        stmt = select(CourseChapter).where(
            CourseChapter.course_id == course_id,
            CourseChapter.user_id == user_id,
        )
        if source_document_ids is not None:
            stmt = stmt.where(CourseChapter.source_document_id.in_(source_document_ids))
        stmt = stmt.order_by(CourseChapter.chapter_index.asc())
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_source_document(
        self,
        source_document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> list[CourseChapter]:
        """List chapters linked to a specific source document ordered by chapter_index ASC."""
        stmt = (
            select(CourseChapter)
            .where(
                CourseChapter.source_document_id == source_document_id,
                CourseChapter.user_id == user_id,
            )
            .order_by(CourseChapter.chapter_index.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_next_chapter_index(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> int:
        """Return the next available 1-based chapter_index for a course."""
        stmt = select(func.coalesce(func.max(CourseChapter.chapter_index), 0)).where(
            CourseChapter.course_id == course_id,
            CourseChapter.user_id == user_id,
        )
        current_max = await self.session.scalar(stmt)
        return int(current_max or 0) + 1

    async def update(self, chapter: CourseChapter, **kwargs: Any) -> CourseChapter:
        """Update fields on a chapter instance and flush changes."""
        self._assert_lock_held(getattr(chapter, "course_id", None))
        allowed_fields = {
            "source_document_id",
            "chapter_index",
            "title",
            "short_description",
            "detailed_summary",
            "key_topics",
            "key_concepts",
            "start_page",
            "end_page",
            "start_chunk_index",
            "end_chunk_index",
            "source_mode",
            "status",
            "generating_started_at",
            "is_edited",
            "clo_ids",
            "summary_scope_mode",
        }
        for key, value in kwargs.items():
            if key in allowed_fields:
                setattr(chapter, key, value)
        chapter.updated_at = datetime.now(UTC)
        await self.session.flush()
        return chapter

    async def delete(self, chapter: CourseChapter) -> None:
        """Delete a course chapter record."""
        self._assert_lock_held(getattr(chapter, "course_id", None))
        await self.session.delete(chapter)
        await self.session.flush()

    async def delete_by_source_document(
        self,
        source_document_id: uuid.UUID,
        user_id: uuid.UUID,
        course_id: uuid.UUID | None = None,
    ) -> int:
        """Delete all chapters created from a specific source document."""
        self._assert_lock_held(course_id)
        stmt = delete(CourseChapter).where(
            CourseChapter.source_document_id == source_document_id,
            CourseChapter.user_id == user_id,
        )
        if course_id is not None:
            stmt = stmt.where(CourseChapter.course_id == course_id)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return int(getattr(result, "rowcount", 0) or 0)


def get_chapter_repo(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ChapterRepository:
    """FastAPI dependency provider for ChapterRepository."""
    return ChapterRepository(session)


__all__ = [
    "CHAPTER_LOCK_NAMESPACE",
    "CHAPTER_LOCK_SESSION_INFO_KEY",
    "ChapterRepository",
    "CourseChapter",
    "assert_course_chapter_lock_held",
    "effective_origin_mode",
    "get_chapter_repo",
]

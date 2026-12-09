"""Course chapter repository and SQLAlchemy model for independent course chapters."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.chapter import CourseChapter


class ChapterRepository:
    """Repository handling database operations for CourseChapter model."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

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
        status: str = "ready",
        id: uuid.UUID | None = None,
    ) -> CourseChapter:
        """Create and persist a new course chapter record."""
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
        status: str = "ready",
        is_edited: bool = False,
        clo_ids: list[Any] | None = None,
        summary_scope_mode: str = "chapter_current",
    ) -> CourseChapter:
        """Idempotently insert or update a chapter keyed on (course_id, chapter_index)."""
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
                "status": insert_stmt.excluded.status,
                "is_edited": insert_stmt.excluded.is_edited,
                "clo_ids": insert_stmt.excluded.clo_ids,
                "summary_scope_mode": insert_stmt.excluded.summary_scope_mode,
                "updated_at": func.now(),
            },
        ).returning(CourseChapter)
        result = await self.session.execute(upsert_stmt)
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
        await self.session.delete(chapter)
        await self.session.flush()

    async def delete_by_source_document(
        self,
        source_document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> int:
        """Delete all chapters created from a specific source document."""
        stmt = delete(CourseChapter).where(
            CourseChapter.source_document_id == source_document_id,
            CourseChapter.user_id == user_id,
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return int(getattr(result, "rowcount", 0) or 0)


def get_chapter_repo(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ChapterRepository:
    """FastAPI dependency provider for ChapterRepository."""
    return ChapterRepository(session)


__all__ = [
    "ChapterRepository",
    "CourseChapter",
    "get_chapter_repo",
]

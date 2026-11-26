"""Course chapter repository and SQLAlchemy model for independent course chapters."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    delete,
    func,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, get_db
from app.repositories.course_repo import Course
from app.repositories.document_repo import Document
from app.repositories.user_repo import User


class CourseChapter(Base):
    """Course chapter model representing course_chapters table."""

    __tablename__ = "course_chapters"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("courses.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    chapter_index: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    short_description: Mapped[str] = mapped_column(
        Text, default="", server_default="", nullable=False
    )
    detailed_summary: Mapped[str] = mapped_column(
        Text, default="", server_default="", nullable=False
    )
    is_edited: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    key_topics: Mapped[Any] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb"), nullable=False
    )
    key_concepts: Mapped[Any] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb"), nullable=False
    )
    start_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    end_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    start_chunk_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    end_chunk_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_mode: Mapped[str] = mapped_column(
        String(30), default="lecture_1to1", server_default="lecture_1to1", nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(20), default="ready", server_default="ready", nullable=False
    )
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence_level: Mapped[str | None] = mapped_column(String(10), nullable=True)
    confidence_breakdown: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    course: Mapped[Course] = relationship("Course", lazy="select")
    user: Mapped[User] = relationship("User", lazy="select")
    source_document: Mapped[Document | None] = relationship("Document", lazy="select")

    __table_args__ = (
        UniqueConstraint("course_id", "chapter_index", name="uq_course_chapters_course_index"),
        Index("idx_course_chapters_course_id", "course_id"),
        CheckConstraint(
            "source_mode IN ('lecture_1to1', 'textbook_toc')",
            name="ck_course_chapters_source_mode",
        ),
        CheckConstraint(
            "status IN ('pending', 'generating', 'ready', 'failed')",
            name="ck_course_chapters_status",
        ),
        CheckConstraint(
            "confidence_score IS NULL OR (confidence_score >= 0 AND confidence_score <= 1)",
            name="ck_course_chapters_confidence_score",
        ),
        CheckConstraint(
            "confidence_level IS NULL OR confidence_level IN ('high', 'medium', 'low')",
            name="ck_course_chapters_confidence_level",
        ),
    )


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
        is_edited: bool = False,
        confidence_score: float | None = None,
        confidence_level: str | None = None,
        confidence_breakdown: dict[str, Any] | None = None,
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
            is_edited=is_edited,
            key_topics=key_topics if key_topics is not None else [],
            key_concepts=key_concepts if key_concepts is not None else [],
            start_page=start_page,
            end_page=end_page,
            start_chunk_index=start_chunk_index,
            end_chunk_index=end_chunk_index,
            source_mode=source_mode,
            status=status,
            confidence_score=confidence_score,
            confidence_level=confidence_level,
            confidence_breakdown=confidence_breakdown,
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
        preserve_edited: bool = False,
        confidence_score: float | None = None,
        confidence_level: str | None = None,
        confidence_breakdown: dict[str, Any] | None = None,
    ) -> CourseChapter:
        """Idempotently insert or update a chapter keyed on (course_id, chapter_index)."""
        if preserve_edited:
            existing = await self.get_by_course_and_index(
                course_id=course_id,
                chapter_index=chapter_index,
                user_id=user_id,
            )
            if existing is not None and bool(getattr(existing, "is_edited", False)):
                existing.source_document_id = source_document_id
                existing.start_page = start_page
                existing.end_page = end_page
                existing.start_chunk_index = start_chunk_index
                existing.end_chunk_index = end_chunk_index
                existing.source_mode = source_mode
                existing.status = status
                if key_topics is not None and not existing.key_topics:
                    existing.key_topics = key_topics
                if key_concepts is not None and not existing.key_concepts:
                    existing.key_concepts = key_concepts
                await self.session.flush()
                return existing

        values = {
            "id": uuid.uuid4(),
            "course_id": course_id,
            "user_id": user_id,
            "source_document_id": source_document_id,
            "chapter_index": chapter_index,
            "title": title.strip()[:500],
            "short_description": short_description,
            "detailed_summary": detailed_summary,
            "is_edited": is_edited,
            "key_topics": key_topics if key_topics is not None else [],
            "key_concepts": key_concepts if key_concepts is not None else [],
            "start_page": start_page,
            "end_page": end_page,
            "start_chunk_index": start_chunk_index,
            "end_chunk_index": end_chunk_index,
            "source_mode": source_mode,
            "status": status,
            "confidence_score": confidence_score,
            "confidence_level": confidence_level,
            "confidence_breakdown": confidence_breakdown,
        }
        insert_stmt = pg_insert(CourseChapter).values(values)
        upsert_stmt = insert_stmt.on_conflict_do_update(
            index_elements=["course_id", "chapter_index"],
            set_={
                "source_document_id": insert_stmt.excluded.source_document_id,
                "title": insert_stmt.excluded.title,
                "short_description": insert_stmt.excluded.short_description,
                "detailed_summary": insert_stmt.excluded.detailed_summary,
                "is_edited": insert_stmt.excluded.is_edited,
                "key_topics": insert_stmt.excluded.key_topics,
                "key_concepts": insert_stmt.excluded.key_concepts,
                "start_page": insert_stmt.excluded.start_page,
                "end_page": insert_stmt.excluded.end_page,
                "start_chunk_index": insert_stmt.excluded.start_chunk_index,
                "end_chunk_index": insert_stmt.excluded.end_chunk_index,
                "source_mode": insert_stmt.excluded.source_mode,
                "status": insert_stmt.excluded.status,
                "confidence_score": insert_stmt.excluded.confidence_score,
                "confidence_level": insert_stmt.excluded.confidence_level,
                "confidence_breakdown": insert_stmt.excluded.confidence_breakdown,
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

    async def list_by_ids(
        self,
        chapter_ids: list[uuid.UUID],
        user_id: uuid.UUID,
        course_id: uuid.UUID | None = None,
    ) -> list[CourseChapter]:
        """List chapters matching chapter_ids strictly scoped to user_id (and optional course_id)."""
        if not chapter_ids:
            return []
        stmt = select(CourseChapter).where(
            CourseChapter.id.in_(chapter_ids),
            CourseChapter.user_id == user_id,
        )
        if course_id is not None:
            stmt = stmt.where(CourseChapter.course_id == course_id)
        stmt = stmt.order_by(CourseChapter.chapter_index.asc())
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
            "is_edited",
            "key_topics",
            "key_concepts",
            "start_page",
            "end_page",
            "start_chunk_index",
            "end_chunk_index",
            "source_mode",
            "status",
            "confidence_score",
            "confidence_level",
            "confidence_breakdown",
        }
        for key, value in kwargs.items():
            if key in allowed_fields:
                setattr(chapter, key, value)
        chapter.updated_at = datetime.now(UTC)
        await self.session.flush()
        return chapter

    async def update_chapter_summary(
        self,
        chapter: CourseChapter,
        content: str,
        short_description: str | None = None,
    ) -> CourseChapter:
        """Overwrite chapter detailed_summary in place and mark is_edited=True."""
        chapter.detailed_summary = content
        if short_description is not None:
            chapter.short_description = short_description
        chapter.is_edited = True
        if chapter.status in ("pending", "generating", "failed"):
            chapter.status = "ready"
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

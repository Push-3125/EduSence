"""Course summary repository and SQLAlchemy model for course-level synthesis (NotebookLM style)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, get_db
from app.repositories.course_repo import Course
from app.repositories.user_repo import User


class CourseSummary(Base):
    """Course summary model representing course_summaries table."""

    __tablename__ = "course_summaries"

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
    overview: Mapped[str] = mapped_column(Text, nullable=False)
    is_edited: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    chapters: Mapped[Any] = mapped_column(JSONB, server_default="[]", default=list, nullable=False)
    key_concepts: Mapped[Any] = mapped_column(JSONB, server_default="[]", default=list, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), server_default="completed", default="completed", nullable=False
    )
    model_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    source_document_ids: Mapped[Any] = mapped_column(
        JSONB, server_default="[]", default=list, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    course: Mapped[Course] = relationship("Course", lazy="select")
    user: Mapped[User] = relationship("User", lazy="select")

    __table_args__ = (
        UniqueConstraint("course_id", name="uq_course_summaries_course"),
        CheckConstraint(
            "status IN ('pending', 'processing', 'completed', 'failed')",
            name="ck_course_summaries_status",
        ),
        Index("idx_course_summaries_user_id", "user_id"),
        Index("idx_course_summaries_course_id", "course_id"),
    )


@dataclass
class CourseSummaryDTO:
    """Decoupled domain DTO for course summaries."""

    id: uuid.UUID
    course_id: uuid.UUID
    user_id: uuid.UUID
    overview: str
    chapters: list[dict[str, Any]]
    key_concepts: list[dict[str, Any]]
    status: str
    model_name: str | None
    source_document_ids: list[str]
    created_at: datetime
    updated_at: datetime
    is_edited: bool = False

    @classmethod
    def from_orm(cls, summary: CourseSummary) -> CourseSummaryDTO:
        return cls(
            id=summary.id,
            course_id=summary.course_id,
            user_id=summary.user_id,
            overview=summary.overview,
            chapters=summary.chapters or [],
            key_concepts=summary.key_concepts or [],
            status=summary.status,
            model_name=summary.model_name,
            source_document_ids=[str(doc_id) for doc_id in (summary.source_document_ids or [])],
            created_at=summary.created_at,
            updated_at=summary.updated_at,
            is_edited=bool(getattr(summary, "is_edited", False)),
        )


class CourseSummaryRepository:
    """Repository handling persistence operations for course summaries."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_course_id(
        self, course_id: uuid.UUID, user_id: uuid.UUID
    ) -> CourseSummary | None:
        """Get course summary enforcing tenant isolation."""
        stmt = select(CourseSummary).where(
            CourseSummary.course_id == course_id,
            CourseSummary.user_id == user_id,
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def upsert_summary(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        overview: str,
        chapters: list[dict[str, Any]],
        key_concepts: list[dict[str, Any]],
        source_document_ids: list[uuid.UUID],
        model_name: str | None = None,
        status: str = "completed",
        is_edited: bool = False,
        preserve_edited_overview: bool = False,
    ) -> CourseSummary:
        """Create or update course summary record."""
        existing = await self.get_by_course_id(course_id=course_id, user_id=user_id)
        if existing:
            if not (preserve_edited_overview and bool(getattr(existing, "is_edited", False))):
                existing.overview = overview
                existing.is_edited = is_edited
            existing.chapters = chapters
            existing.key_concepts = key_concepts
            existing.source_document_ids = [str(d) for d in source_document_ids]
            existing.model_name = model_name
            existing.status = status
            existing.updated_at = datetime.now(UTC)
            await self.session.flush()
            return existing

        bind = self.session.get_bind() if hasattr(self.session, "get_bind") else None
        if bind is not None and getattr(bind.dialect, "name", None) == "postgresql":
            from sqlalchemy.dialects.postgresql import insert as pg_insert

            stmt = (
                pg_insert(CourseSummary)
                .values(
                    course_id=course_id,
                    user_id=user_id,
                    overview=overview,
                    is_edited=is_edited,
                    chapters=chapters,
                    key_concepts=key_concepts,
                    source_document_ids=[str(d) for d in source_document_ids],
                    model_name=model_name,
                    status=status,
                )
                .on_conflict_do_update(
                    constraint="uq_course_summaries_course",
                    set_={
                        "user_id": user_id,
                        "overview": overview,
                        "is_edited": is_edited,
                        "chapters": chapters,
                        "key_concepts": key_concepts,
                        "source_document_ids": [str(d) for d in source_document_ids],
                        "model_name": model_name,
                        "status": status,
                        "updated_at": datetime.now(UTC),
                    },
                )
                .returning(CourseSummary)
            )
            result = await self.session.execute(stmt)
            return result.scalar_one()

        summary = CourseSummary(
            course_id=course_id,
            user_id=user_id,
            overview=overview,
            is_edited=is_edited,
            chapters=chapters,
            key_concepts=key_concepts,
            source_document_ids=[str(d) for d in source_document_ids],
            model_name=model_name,
            status=status,
        )
        self.session.add(summary)
        await self.session.flush()
        return summary

    async def update_overview_content(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        content: str,
    ) -> CourseSummary | None:
        """Overwrite course summary overview in place and mark is_edited=True."""
        existing = await self.get_by_course_id(course_id=course_id, user_id=user_id)
        if not existing:
            return None
        existing.overview = content
        existing.is_edited = True
        existing.updated_at = datetime.now(UTC)
        await self.session.flush()
        return existing

    async def sync_chapter_preview(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        chapter_index: int,
        short_description: str,
    ) -> None:
        """Sync updated chapter short_description into course_summaries.chapters JSONB if present."""
        existing = await self.get_by_course_id(course_id=course_id, user_id=user_id)
        if not existing or not isinstance(existing.chapters, list):
            return
        updated_chapters: list[dict[str, Any]] = []
        changed = False
        for item in existing.chapters:
            if isinstance(item, dict) and int(item.get("chapter_index") or -1) == chapter_index:
                new_item = dict(item)
                new_item["description"] = short_description
                updated_chapters.append(new_item)
                changed = True
            else:
                updated_chapters.append(item)
        if changed:
            existing.chapters = updated_chapters
            existing.updated_at = datetime.now(UTC)
            await self.session.flush()


def get_course_summary_repo(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> CourseSummaryRepository:
    """FastAPI dependency provider for CourseSummaryRepository."""
    return CourseSummaryRepository(session)


__all__ = [
    "CourseSummary",
    "CourseSummaryDTO",
    "CourseSummaryRepository",
    "get_course_summary_repo",
]

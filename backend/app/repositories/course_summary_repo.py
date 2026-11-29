"""Course summary repository and SQLAlchemy model for course-level synthesis (NotebookLM style)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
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
    chapters: Mapped[Any] = mapped_column(JSONB, server_default="[]", default=list, nullable=False)
    key_concepts: Mapped[Any] = mapped_column(JSONB, server_default="[]", default=list, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), server_default="completed", default="completed", nullable=False
    )
    model_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    source_document_ids: Mapped[Any] = mapped_column(
        JSONB, server_default="[]", default=list, nullable=False
    )
    is_edited: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    clo_ids: Mapped[Any] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb"), nullable=False
    )
    summary_scope_mode: Mapped[str] = mapped_column(
        String(30), default="document_outline", server_default="document_outline", nullable=False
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
        CheckConstraint(
            "summary_scope_mode IN ('chapter_current', 'chapter_cluster', 'document_outline')",
            name="ck_course_summaries_scope_mode",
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
    clo_ids: list[str] = field(default_factory=list)
    summary_scope_mode: str = "document_outline"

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
            clo_ids=[str(c) for c in (getattr(summary, "clo_ids", None) or [])],
            summary_scope_mode=getattr(summary, "summary_scope_mode", None) or "document_outline",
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
        clo_ids: list[str] | None = None,
        summary_scope_mode: str = "document_outline",
    ) -> CourseSummary:
        """Create or update course summary record."""
        existing = await self.get_by_course_id(course_id=course_id, user_id=user_id)
        if existing:
            existing.overview = overview
            existing.chapters = chapters
            existing.key_concepts = key_concepts
            existing.source_document_ids = [str(d) for d in source_document_ids]
            existing.model_name = model_name
            existing.status = status
            existing.is_edited = is_edited
            if clo_ids is not None:
                existing.clo_ids = clo_ids
            existing.summary_scope_mode = summary_scope_mode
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
                    chapters=chapters,
                    key_concepts=key_concepts,
                    source_document_ids=[str(d) for d in source_document_ids],
                    model_name=model_name,
                    status=status,
                    is_edited=is_edited,
                    clo_ids=clo_ids if clo_ids is not None else [],
                    summary_scope_mode=summary_scope_mode,
                )
                .on_conflict_do_update(
                    constraint="uq_course_summaries_course",
                    set_={
                        "user_id": user_id,
                        "overview": overview,
                        "chapters": chapters,
                        "key_concepts": key_concepts,
                        "source_document_ids": [str(d) for d in source_document_ids],
                        "model_name": model_name,
                        "status": status,
                        "is_edited": is_edited,
                        "clo_ids": clo_ids if clo_ids is not None else [],
                        "summary_scope_mode": summary_scope_mode,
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
            chapters=chapters,
            key_concepts=key_concepts,
            source_document_ids=[str(d) for d in source_document_ids],
            model_name=model_name,
            status=status,
            is_edited=is_edited,
            clo_ids=clo_ids if clo_ids is not None else [],
            summary_scope_mode=summary_scope_mode,
        )
        self.session.add(summary)
        await self.session.flush()
        return summary

    async def update_summary(
        self,
        summary: CourseSummary,
        *,
        overview: str | None = None,
        chapters: list[dict[str, Any]] | None = None,
        key_concepts: list[dict[str, Any]] | None = None,
        is_edited: bool | None = None,
        clo_ids: list[str] | None = None,
        summary_scope_mode: str | None = None,
    ) -> CourseSummary:
        """Partially update an existing course summary inline (YC 1)."""
        if overview is not None:
            summary.overview = overview
        if chapters is not None:
            summary.chapters = chapters
        if key_concepts is not None:
            summary.key_concepts = key_concepts
        if is_edited is not None:
            summary.is_edited = is_edited
        if clo_ids is not None:
            summary.clo_ids = clo_ids
        if summary_scope_mode is not None:
            summary.summary_scope_mode = summary_scope_mode
        summary.updated_at = datetime.now(UTC)
        await self.session.flush()
        return summary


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

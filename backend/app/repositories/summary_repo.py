"""Document summary repository and SQLAlchemy model (TASK-M5-01 / US 2.14).

Adheres strictly to:
- Invariant 2: Repositories encapsulate database operations.
- Invariant 6: Strict tenant isolation. Every query and operation filters by user_id.
"""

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
from app.repositories.chapter_repo import CourseChapter
from app.repositories.course_repo import Course
from app.repositories.document_repo import Document
from app.repositories.user_repo import User


class DocumentSummary(Base):
    """Document summary model representing document_summaries table."""

    __tablename__ = "document_summaries"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=True,
    )
    course_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("courses.id", ondelete="CASCADE"),
        nullable=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    summary_type: Mapped[str] = mapped_column(
        String(20), default="detailed", server_default="detailed", nullable=False
    )
    scope_mode: Mapped[str] = mapped_column(
        String(30),
        default="document_outline",
        server_default="document_outline",
        nullable=False,
    )
    chapter_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("course_chapters.id", ondelete="CASCADE"),
        nullable=True,
    )
    chapter_ids: Mapped[Any] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb"), nullable=False
    )
    scope_key: Mapped[str] = mapped_column(
        String(255), default="outline", server_default="outline", nullable=False
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    is_edited: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    model_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence_level: Mapped[str | None] = mapped_column(String(10), nullable=True)
    confidence_breakdown: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    document: Mapped[Document | None] = relationship("Document", lazy="select")
    course: Mapped[Course | None] = relationship("Course", lazy="select")
    chapter: Mapped[CourseChapter | None] = relationship("CourseChapter", lazy="select")
    user: Mapped[User] = relationship("User", lazy="select")

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "scope_key",
            name="uq_document_summaries_user_scope_key",
        ),
        CheckConstraint(
            "summary_type IN ('brief', 'general', 'detailed')",
            name="ck_document_summaries_type",
        ),
        CheckConstraint(
            "scope_mode IN ('chapter_current', 'chapter_cluster', 'document_outline')",
            name="ck_document_summaries_scope_mode",
        ),
        CheckConstraint(
            "document_id IS NOT NULL OR course_id IS NOT NULL",
            name="ck_document_summaries_owner_target",
        ),
        CheckConstraint(
            "length(btrim(content)) > 0",
            name="ck_document_summaries_content_nonempty",
        ),
        CheckConstraint(
            "confidence_score IS NULL OR (confidence_score >= 0 AND confidence_score <= 1)",
            name="ck_document_summaries_confidence_score",
        ),
        CheckConstraint(
            "confidence_level IS NULL OR confidence_level IN ('high', 'medium', 'low')",
            name="ck_document_summaries_confidence_level",
        ),
        Index("idx_document_summaries_document_id", "document_id"),
        Index("idx_document_summaries_course_id", "course_id"),
        Index("idx_document_summaries_user_created", "user_id", text("created_at DESC")),
    )


class SummaryRepository:
    """Repository handling database operations for DocumentSummary model."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_summary(
        self,
        document_id: uuid.UUID | None,
        user_id: uuid.UUID,
        summary_type: str = "detailed",
        content: str = "",
        model_name: str | None = None,
        course_id: uuid.UUID | None = None,
        scope_mode: str = "document_outline",
        chapter_id: uuid.UUID | None = None,
        chapter_ids: list[uuid.UUID] | list[str] | None = None,
        scope_key: str | None = None,
        confidence_score: float | None = None,
        confidence_level: str | None = None,
        confidence_breakdown: dict[str, Any] | None = None,
    ) -> DocumentSummary:
        """Create and persist a new document summary."""
        summary_id = uuid.uuid4()
        resolved_scope_key = scope_key or f"legacy:{summary_id}"
        normalized_chapter_ids = [str(cid) for cid in (chapter_ids or [])]
        summary = DocumentSummary(
            id=summary_id,
            document_id=document_id,
            course_id=course_id,
            user_id=user_id,
            summary_type=summary_type,
            scope_mode=scope_mode,
            chapter_id=chapter_id,
            chapter_ids=normalized_chapter_ids,
            scope_key=resolved_scope_key,
            content=content,
            model_name=model_name,
            confidence_score=confidence_score,
            confidence_level=confidence_level,
            confidence_breakdown=confidence_breakdown,
        )
        self.session.add(summary)
        await self.session.flush()
        return summary

    async def get_by_scope_key(
        self,
        user_id: uuid.UUID,
        scope_key: str,
    ) -> DocumentSummary | None:
        """Fetch an active scoped summary by (user_id, scope_key)."""
        stmt = select(DocumentSummary).where(
            DocumentSummary.user_id == user_id,
            DocumentSummary.scope_key == scope_key,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def upsert_scoped_summary(
        self,
        user_id: uuid.UUID,
        scope_mode: str,
        scope_key: str,
        content: str,
        model_name: str | None = None,
        document_id: uuid.UUID | None = None,
        course_id: uuid.UUID | None = None,
        chapter_id: uuid.UUID | None = None,
        chapter_ids: list[uuid.UUID] | list[str] | None = None,
        is_edited: bool = False,
        confidence_score: float | None = None,
        confidence_level: str | None = None,
        confidence_breakdown: dict[str, Any] | None = None,
    ) -> DocumentSummary:
        """Insert or overwrite the single active summary for (user_id, scope_key)."""
        normalized_chapter_ids = [str(cid) for cid in (chapter_ids or [])]
        existing = await self.get_by_scope_key(user_id=user_id, scope_key=scope_key)
        now = datetime.now(UTC)
        if existing is not None:
            existing.document_id = document_id
            existing.course_id = course_id
            existing.summary_type = "detailed"
            existing.scope_mode = scope_mode
            existing.chapter_id = chapter_id
            existing.chapter_ids = normalized_chapter_ids
            existing.content = content
            existing.is_edited = is_edited
            existing.model_name = model_name
            existing.confidence_score = confidence_score
            existing.confidence_level = confidence_level
            existing.confidence_breakdown = confidence_breakdown
            existing.updated_at = now
            await self.session.flush()
            return existing

        summary = DocumentSummary(
            id=uuid.uuid4(),
            document_id=document_id,
            course_id=course_id,
            user_id=user_id,
            summary_type="detailed",
            scope_mode=scope_mode,
            chapter_id=chapter_id,
            chapter_ids=normalized_chapter_ids,
            scope_key=scope_key,
            content=content,
            is_edited=is_edited,
            model_name=model_name,
            confidence_score=confidence_score,
            confidence_level=confidence_level,
            confidence_breakdown=confidence_breakdown,
            created_at=now,
            updated_at=now,
        )
        self.session.add(summary)
        await self.session.flush()
        return summary

    async def get_summary(
        self,
        user_id: uuid.UUID,
        summary_id: uuid.UUID,
    ) -> DocumentSummary | None:
        """Fetch summary by ID ensuring strict tenant isolation."""
        stmt = select(DocumentSummary).where(
            DocumentSummary.id == summary_id,
            DocumentSummary.user_id == user_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_summaries_by_document(
        self,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
    ) -> list[DocumentSummary]:
        """List all summaries for a specific document scoped to authenticated user."""
        stmt = (
            select(DocumentSummary)
            .where(
                DocumentSummary.document_id == document_id,
                DocumentSummary.user_id == user_id,
            )
            .order_by(DocumentSummary.updated_at.desc(), DocumentSummary.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_summaries_by_course(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        scope_mode: str | None = None,
    ) -> list[DocumentSummary]:
        """List all scoped summaries (outline / cluster / chapter) for a course."""
        stmt = select(DocumentSummary).where(
            DocumentSummary.course_id == course_id,
            DocumentSummary.user_id == user_id,
        )
        if scope_mode:
            stmt = stmt.where(DocumentSummary.scope_mode == scope_mode)
        stmt = stmt.order_by(
            DocumentSummary.updated_at.desc(),
            DocumentSummary.created_at.desc(),
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def delete_summary(
        self,
        user_id: uuid.UUID,
        summary_id: uuid.UUID,
    ) -> bool:
        """Delete summary by ID ensuring strict tenant isolation."""
        summary = await self.get_summary(user_id=user_id, summary_id=summary_id)
        if not summary:
            return False
        await self.session.delete(summary)
        await self.session.flush()
        return True

    async def update_summary_content(
        self,
        user_id: uuid.UUID,
        summary_id: uuid.UUID,
        content: str,
    ) -> DocumentSummary | None:
        """Overwrite summary content in place, marking is_edited=True and updated_at=now()."""
        summary = await self.get_summary(user_id=user_id, summary_id=summary_id)
        if not summary:
            return None
        summary.content = content
        summary.is_edited = True
        summary.updated_at = datetime.now(UTC)
        await self.session.flush()
        return summary

    async def get_latest_for_document(
        self,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
    ) -> DocumentSummary | None:
        """Fetch latest summary for a document, prioritizing user-edited summaries then newest."""
        stmt = (
            select(DocumentSummary)
            .where(
                DocumentSummary.document_id == document_id,
                DocumentSummary.user_id == user_id,
            )
            .order_by(
                DocumentSummary.is_edited.desc(),
                DocumentSummary.updated_at.desc(),
                DocumentSummary.created_at.desc(),
            )
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()


async def get_summary_repo(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> SummaryRepository:
    """FastAPI dependency provider for SummaryRepository."""
    return SummaryRepository(session)

"""SQLAlchemy ORM models for chapter domain."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    BigInteger,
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
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.course import Course
    from app.models.document import Document
    from app.models.user import User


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
    origin_mode: Mapped[str | None] = mapped_column(
        String(30), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(20), default="ready", server_default="ready", nullable=False
    )
    is_edited: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    clo_ids: Mapped[Any] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb"), nullable=False
    )
    summary_scope_mode: Mapped[str] = mapped_column(
        String(30), default="chapter_current", server_default="chapter_current", nullable=False
    )
    content_version: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    summary_based_on_version: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )
    summary_generation_seq: Mapped[int] = mapped_column(
        BigInteger, default=0, server_default="0", nullable=False
    )
    generating_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    course: Mapped[Course] = relationship("Course", lazy="select")
    user: Mapped[User] = relationship("User", lazy="select")
    source_document: Mapped[Document | None] = relationship(
        "Document", foreign_keys=[source_document_id], post_update=True, lazy="select"
    )

    __table_args__ = (
        UniqueConstraint("course_id", "chapter_index", name="uq_course_chapters_course_index"),
        Index("idx_course_chapters_course_id", "course_id"),
        Index("idx_course_chapters_source_document_id", "source_document_id"),
        CheckConstraint(
            "source_mode IN ('lecture_1to1', 'textbook_toc', 'syllabus_outline')",
            name="ck_course_chapters_source_mode",
        ),
        CheckConstraint(
            "origin_mode IS NULL OR origin_mode IN ('lecture_1to1', 'textbook_toc', 'syllabus_outline')",
            name="ck_course_chapters_origin_mode",
        ),
        CheckConstraint(
            "status IN ('pending', 'generating', 'ready', 'failed')",
            name="ck_course_chapters_status",
        ),
        CheckConstraint(
            "summary_scope_mode IN ('chapter_current', 'chapter_cluster', 'document_outline')",
            name="ck_course_chapters_scope_mode",
        ),
    )


class ChapterMatchSuggestion(Base):
    """Pending manual confirmation suggestion when chapter auto-alignment is ambiguous."""

    __tablename__ = "chapter_match_suggestions"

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
    source_chapter_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("course_chapters.id", ondelete="CASCADE"),
        nullable=False,
    )
    target_chapter_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("course_chapters.id", ondelete="CASCADE"),
        nullable=False,
    )
    similarity_score: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default="pending", server_default="pending", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (
        Index(
            "uq_chapter_match_suggestions_pending_pair",
            "course_id",
            "source_chapter_id",
            "target_chapter_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
        Index("idx_chapter_match_suggestions_course_status", "course_id", "status"),
        Index("idx_chapter_match_suggestions_source_chapter_id", "source_chapter_id"),
        Index("idx_chapter_match_suggestions_target_chapter_id", "target_chapter_id"),
        CheckConstraint(
            "status IN ('pending', 'accepted', 'rejected')",
            name="ck_chapter_match_suggestions_status",
        ),
    )


__all__ = [
    "ChapterMatchSuggestion",
    "CourseChapter",
]

"""SQLAlchemy ORM models for course_summary domain."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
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
    from app.models.user import User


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
    based_on_structure_version: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )
    summary_generation_seq: Mapped[int] = mapped_column(
        BigInteger, default=0, server_default="0", nullable=False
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


__all__ = [
    "CourseSummary",
]

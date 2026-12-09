"""SQLAlchemy ORM models for clo domain."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class CourseCLO(Base):
    """Course Learning Outcome (CLO) scoped strictly to (course_id, user_id)."""

    __tablename__ = "course_clos"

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
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(30), default="manual", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("course_id", "code", name="uq_course_clos_course_code"),
        CheckConstraint(
            "source IN ('manual', 'syllabus_ai')",
            name="ck_course_clos_source",
        ),
        Index("idx_course_clos_course_id", "course_id"),
        Index("idx_course_clos_user_course", "user_id", "course_id"),
    )


class ChapterCLOMapping(Base):
    """Many-to-many mapping between a course chapter and its target CLOs."""

    __tablename__ = "chapter_clo_mappings"

    chapter_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("course_chapters.id", ondelete="CASCADE"),
        primary_key=True,
    )
    clo_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("course_clos.id", ondelete="CASCADE"),
        primary_key=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("idx_chapter_clo_mappings_clo_id", "clo_id"),
        Index("idx_chapter_clo_mappings_chapter_id", "chapter_id"),
    )


__all__ = [
    "CourseCLO",
    "ChapterCLOMapping",
]

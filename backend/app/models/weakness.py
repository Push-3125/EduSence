"""SQLAlchemy ORM models for weakness domain."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class UserWeaknessProfile(Base):
    """Weakness profile per (user_id, course_id, chapter_id, clo_id)."""

    __tablename__ = "user_weakness_profiles"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("courses.id", ondelete="CASCADE"),
        nullable=False,
    )
    chapter_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("course_chapters.id", ondelete="CASCADE"),
        nullable=True,
    )
    clo_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("course_clos.id", ondelete="CASCADE"),
        nullable=True,
    )
    topic_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    weighted_score: Mapped[float] = mapped_column(
        Float, server_default="0.0", default=0.0, nullable=False
    )
    questions_answered: Mapped[int] = mapped_column(
        Integer, server_default="0", default=0, nullable=False
    )
    is_weak: Mapped[bool] = mapped_column(
        Boolean, server_default=text("false"), default=False, nullable=False
    )
    last_attempt_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        default=lambda: datetime.now(UTC),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "weighted_score >= 0.0 AND weighted_score <= 1.0",
            name="ck_user_weakness_score_bounds",
        ),
        CheckConstraint(
            "questions_answered >= 0",
            name="ck_user_weakness_questions_answered",
        ),
        UniqueConstraint(
            "user_id",
            "course_id",
            "chapter_id",
            "clo_id",
            name="uq_user_weakness_scope",
            postgresql_nulls_not_distinct=True,
        ),
        Index("idx_user_weakness_user_course_weak", "user_id", "course_id", "is_weak"),
        Index(
            "idx_user_weakness_lookup",
            "user_id",
            "course_id",
            "chapter_id",
            "clo_id",
        ),
    )


__all__ = [
    "UserWeaknessProfile",
]

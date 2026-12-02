"""SQLAlchemy ORM models for progress domain."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.course import Course
    from app.models.user import User


class CourseProgress(Base):
    """CourseProgress model representing course_progress table."""

    __tablename__ = "course_progress"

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
    study_items_total: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    study_items_completed: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    progress_percent: Mapped[float] = mapped_column(
        Numeric(5, 2), default=0.0, server_default="0", nullable=False
    )
    risk_status: Mapped[str] = mapped_column(
        String(20), default="on_track", server_default="on_track", nullable=False
    )
    last_calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        default=lambda: datetime.now(UTC),
        nullable=False,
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

    course: Mapped[Course] = relationship("Course", lazy="select")
    user: Mapped[User] = relationship("User", lazy="select")

    __table_args__ = (
        UniqueConstraint("user_id", "course_id", name="uq_course_progress_user_course"),
        Index("idx_course_progress_course_id", "course_id"),
        CheckConstraint(
            "study_items_total >= 0 AND study_items_completed >= 0 "
            "AND study_items_completed <= study_items_total",
            name="ck_course_progress_counts",
        ),
        CheckConstraint(
            "progress_percent BETWEEN 0 AND 100",
            name="ck_course_progress_percent",
        ),
        CheckConstraint(
            "risk_status IN ('on_track', 'at_risk', 'overdue')",
            name="ck_course_progress_risk",
        ),
    )


__all__ = [
    "CourseProgress",
]

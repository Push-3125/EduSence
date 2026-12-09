"""SQLAlchemy ORM models for study_plan domain."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.course import Course
    from app.models.user import User


class StudyPlan(Base):
    """StudyPlan model representing study_plans table."""

    __tablename__ = "study_plans"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default="draft", server_default="draft", nullable=False
    )
    generated_by_ai: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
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

    items: Mapped[list[StudyPlanItem]] = relationship(
        "StudyPlanItem",
        back_populates="plan",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="[StudyPlanItem.scheduled_start.asc(), StudyPlanItem.display_order.asc()]",
    )
    user: Mapped[User] = relationship("User", lazy="select")

    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="ck_study_plans_date"),
        CheckConstraint(
            "status IN ('draft', 'active', 'completed', 'archived')",
            name="ck_study_plans_status",
        ),
        Index("idx_study_plans_user_status", "user_id", "status"),
    )


class StudyPlanItem(Base):
    """StudyPlanItem model representing study_plan_items table."""

    __tablename__ = "study_plan_items"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    study_plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("study_plans.id", ondelete="CASCADE"),
        nullable=False,
    )
    course_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("courses.id", ondelete="SET NULL"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    scheduled_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    scheduled_end: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(20), default="pending", server_default="pending", nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    accepted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    display_order: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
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

    plan: Mapped[StudyPlan] = relationship("StudyPlan", back_populates="items")
    course: Mapped[Course | None] = relationship("Course", lazy="select")

    __table_args__ = (
        CheckConstraint(
            "scheduled_end IS NULL OR scheduled_end > scheduled_start",
            name="ck_study_plan_items_time",
        ),
        CheckConstraint(
            "status IN ('pending', 'accepted', 'in_progress', 'completed', 'dismissed')",
            name="ck_study_plan_items_status",
        ),
        CheckConstraint(
            "status NOT IN ('accepted', 'in_progress', 'completed') OR accepted_at IS NOT NULL",
            name="ck_study_plan_items_accepted_at",
        ),
        CheckConstraint(
            "status <> 'completed' OR completed_at IS NOT NULL",
            name="ck_study_plan_items_completed_at",
        ),
        CheckConstraint("display_order >= 0", name="ck_study_plan_items_order"),
        Index("idx_study_plan_items_plan_status_start", "study_plan_id", "status", "scheduled_start"),
        Index("idx_study_plan_items_course_status", "course_id", "status"),
    )


__all__ = [
    "StudyPlan",
    "StudyPlanItem",
]

"""SQLAlchemy ORM models for job domain."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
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
    from app.models.user import User


STATUS_TO_API: dict[str, str] = {
    "processing": "running",
    "succeeded": "completed",
}


class BackgroundJob(Base):
    """Background job model representing background_jobs table."""

    __tablename__ = "background_jobs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    job_type: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="queued", nullable=False)
    progress: Mapped[int] = mapped_column(SmallInteger, default=0, nullable=False)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str] = mapped_column(
        String(255), nullable=False, default=lambda: str(uuid.uuid4())
    )
    attempt_count: Mapped[int] = mapped_column(SmallInteger, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(SmallInteger, default=3, nullable=False)
    queued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    heartbeat_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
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

    user: Mapped[User | None] = relationship("User", lazy="select")

    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_background_jobs_idempotency_key"),
        Index("idx_background_jobs_status_queued", "status", "queued_at"),
        Index("idx_background_jobs_user_created", "user_id", text("created_at DESC")),
        CheckConstraint(
            "status IN ('queued', 'processing', 'succeeded', 'failed', 'cancelled')",
            name="ck_background_jobs_status",
        ),
        CheckConstraint("progress BETWEEN 0 AND 100", name="ck_background_jobs_progress"),
        CheckConstraint(
            "attempt_count >= 0 AND max_attempts > 0",
            name="ck_background_jobs_attempts",
        ),
    )

    @property
    def progress_percent(self) -> int:
        """Alias property for progress column."""
        return self.progress

    @progress_percent.setter
    def progress_percent(self, value: int) -> None:
        self.progress = value

    @property
    def result_payload(self) -> dict[str, Any] | None:
        """Alias property for result column."""
        return self.result

    @result_payload.setter
    def result_payload(self, value: dict[str, Any] | None) -> None:
        self.result = value


    @property
    def completed_at(self) -> datetime | None:
        """Alias property for finished_at column."""
        return self.finished_at

    @completed_at.setter
    def completed_at(self, value: datetime | None) -> None:
        self.finished_at = value

    @property
    def api_status(self) -> str:
        """Normalized status string for API consumers ('running', 'completed', etc.)."""
        return STATUS_TO_API.get(self.status, self.status)


class TaskIdempotency(Base):
    """PostgreSQL-backed idempotency state tracking for worker tasks (e.g. subscription downgrade)."""

    __tablename__ = "task_idempotency"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    idempotency_key: Mapped[str] = mapped_column(
        String(255), nullable=False
    )
    task_type: Mapped[str] = mapped_column(String(50), nullable=False)
    state: Mapped[str] = mapped_column(String(20), default="in_progress", nullable=False)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_task_idempotency_key"),
        CheckConstraint(
            "state IN ('in_progress', 'done', 'failed')", name="ck_task_idempotency_state"
        ),
    )


__all__ = [
    "BackgroundJob",
    "TaskIdempotency",
]

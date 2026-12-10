"""SQLAlchemy ORM models for practice domain."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Numeric,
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
    from app.models.question import Question, QuestionBank
    from app.models.user import User


class PracticeAttempt(Base):
    """Practice attempt model representing practice_attempts table."""

    __tablename__ = "practice_attempts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    question_bank_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("question_banks.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        server_default="in_progress",
        default="in_progress",
        nullable=False,
    )
    total_score: Mapped[float | None] = mapped_column(
        Numeric(10, 2, asdecimal=False), nullable=True
    )
    max_score: Mapped[float | None] = mapped_column(
        Numeric(10, 2, asdecimal=False), nullable=True, default=10.0
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    graded_at: Mapped[datetime | None] = mapped_column(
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

    results: Mapped[list[PracticeAnswerResult]] = relationship(
        "PracticeAnswerResult",
        back_populates="attempt",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="PracticeAnswerResult.created_at.asc()",
    )
    bank: Mapped[QuestionBank] = relationship(
        "QuestionBank",
        lazy="selectin",
    )
    user: Mapped[User] = relationship(
        "User",
        lazy="select",
    )
    files: Mapped[list[AttemptFile]] = relationship(
        "AttemptFile",
        back_populates="attempt",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="AttemptFile.created_at.asc()",
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('in_progress', 'submitted', 'grading', 'graded', 'failed', 'grading_failed', "
            "'pending_regrade')",
            name="ck_practice_attempts_status",
        ),
        CheckConstraint(
            "(total_score IS NULL OR total_score >= 0) "
            "AND (max_score IS NULL OR max_score >= 0) "
            "AND (total_score IS NULL OR max_score IS NULL OR total_score <= max_score)",
            name="ck_practice_attempts_scores",
        ),
        Index("idx_practice_attempts_bank_id", "question_bank_id"),
        Index(
            "idx_practice_attempts_user_bank_status",
            "user_id",
            "question_bank_id",
            "status",
            text("created_at DESC"),
        ),
        Index("idx_practice_attempts_user_created", "user_id", text("created_at DESC")),
    )


class PracticeAnswerResult(Base):
    """Practice answer result model representing practice_answer_results table."""

    __tablename__ = "practice_answer_results"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    attempt_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("practice_attempts.id", ondelete="CASCADE"),
        nullable=False,
    )
    question_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("questions.id", ondelete="CASCADE"),
        nullable=False,
    )
    answer_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    score: Mapped[float | None] = mapped_column(
        Numeric(10, 2, asdecimal=False), nullable=True
    )
    max_score: Mapped[float | None] = mapped_column(
        Numeric(10, 2, asdecimal=False), nullable=True
    )
    feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    rubric_breakdown: Mapped[Any | None] = mapped_column(JSONB, nullable=True)
    reference_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    grader_model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence_level: Mapped[str | None] = mapped_column(String(20), nullable=True)
    confidence_breakdown: Mapped[Any | None] = mapped_column(JSONB, nullable=True)
    grading_tier: Mapped[str | None] = mapped_column(String(30), nullable=True)
    semantic_similarity: Mapped[float | None] = mapped_column(Float, nullable=True)
    needs_review: Mapped[bool] = mapped_column(
        Boolean, server_default=text("false"), default=False, nullable=False
    )
    cited_chunk_ids: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    graded_at: Mapped[datetime | None] = mapped_column(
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

    attempt: Mapped[PracticeAttempt] = relationship(
        "PracticeAttempt",
        back_populates="results",
        lazy="select",
    )
    question: Mapped[Question] = relationship(
        "Question",
        lazy="selectin",
    )

    __table_args__ = (
        UniqueConstraint(
            "attempt_id",
            "question_id",
            name="uq_practice_answer_results_attempt_question",
        ),
        CheckConstraint(
            "(score IS NULL OR score >= 0) "
            "AND (max_score IS NULL OR max_score >= 0) "
            "AND (score IS NULL OR max_score IS NULL OR score <= max_score)",
            name="ck_practice_answer_results_scores",
        ),
        Index("idx_practice_answer_results_attempt_id", "attempt_id"),
        Index("idx_practice_answer_results_question_id", "question_id"),
    )


class AttemptFile(Base):
    """Attempt file model representing attempt_files table (NR-04)."""

    __tablename__ = "attempt_files"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    attempt_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("practice_attempts.id", ondelete="CASCADE"),
        nullable=False,
    )
    question_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("questions.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    minio_key: Mapped[str] = mapped_column(String(512), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )

    attempt: Mapped[PracticeAttempt] = relationship(
        "PracticeAttempt",
        back_populates="files",
    )
    question: Mapped[Question] = relationship(
        "Question",
        lazy="select",
    )
    user: Mapped[User] = relationship(
        "User",
        lazy="select",
    )

    __table_args__ = (
        Index("idx_attempt_files_attempt_id", "attempt_id"),
        Index("idx_attempt_files_question_id", "question_id"),
        Index("idx_attempt_files_user_id", "user_id"),
        Index("idx_attempt_files_attempt_question", "attempt_id", "question_id"),
    )


__all__ = [
    "PracticeAttempt",
    "PracticeAnswerResult",
    "AttemptFile",
]

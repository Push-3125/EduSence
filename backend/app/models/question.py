"""SQLAlchemy ORM models for question domain."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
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

from app.core.config import settings
from app.core.database import Base

if TYPE_CHECKING:
    from app.models.course import Course
    from app.models.document import Document
    from app.models.user import User


class QuestionBank(Base):
    """Question bank model representing question_banks table."""

    __tablename__ = "question_banks"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    course_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("courses.id", ondelete="SET NULL"),
        nullable=True,
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    chapter_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("course_chapters.id", name="fk_question_banks_chapter", ondelete="SET NULL"),
        nullable=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    bank_type: Mapped[str] = mapped_column(
        String(30), server_default="document", default="document", nullable=False
    )
    preset_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    chapter_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    chapter_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), server_default="ACTIVE", default="ACTIVE", nullable=False
    )
    question_count: Mapped[int] = mapped_column(
        Integer, server_default=text("0"), default=0, nullable=False
    )
    source_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    questions: Mapped[list[Question]] = relationship(
        "Question",
        back_populates="question_bank",
        order_by="Question.created_at.asc()",
        cascade="all, delete-orphan",
        lazy="raise",
    )
    bank_items: Mapped[list[QuestionBankItem]] = relationship(
        "QuestionBankItem",
        back_populates="bank",
        order_by="QuestionBankItem.position.asc()",
        cascade="all, delete-orphan",
        lazy="raise",
    )
    user: Mapped[User] = relationship("User", lazy="select")
    course: Mapped[Course | None] = relationship("Course", lazy="select")
    document: Mapped[Document | None] = relationship("Document", lazy="select")

    @property
    def effective_questions(self) -> list[Question]:
        """Return questions via M2M question_bank_items if present, else legacy question_bank_id relation."""
        if self.bank_items:
            ordered = sorted(self.bank_items, key=lambda item: item.position)
            resolved = [item.question for item in ordered if item.question is not None]
            if resolved:
                return resolved
        return list(self.questions or [])

    __table_args__ = (
        Index("idx_question_banks_user_created", "user_id", text("created_at DESC")),
        Index("idx_question_banks_course_preset", "course_id", "preset_type"),
        Index("idx_question_banks_user_status_count", "user_id", "status", "question_count"),
        Index("idx_question_banks_document_id", "document_id"),
        Index("idx_question_banks_chapter_id", "chapter_id"),
    )


class Question(Base):
    """Question model representing questions table."""

    __tablename__ = "questions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    question_bank_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("question_banks.id", ondelete="CASCADE"),
        nullable=False,
    )
    course_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("courses.id", ondelete="CASCADE"),
        nullable=True,
    )
    chapter_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("course_chapters.id", ondelete="SET NULL"),
        nullable=True,
    )
    question_type: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    options: Mapped[Any | None] = mapped_column(JSONB, nullable=True)
    correct_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    difficulty: Mapped[str] = mapped_column(
        String(10), server_default="medium", default="medium", nullable=False
    )
    taxonomy_level: Mapped[str | None] = mapped_column(
        String(30), server_default="comprehension", default="comprehension", nullable=True
    )
    chapter_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    chapter_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    question_embedding: Mapped[list[float] | None] = mapped_column(
        Vector(settings.embedding_dimension), nullable=True
    )
    accepted_synonyms: Mapped[list[str]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb"), default=list, nullable=False
    )
    clo_ids: Mapped[list[str]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb"), default=list, nullable=False
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    is_visible_to_creator: Mapped[bool] = mapped_column(
        Boolean, server_default=text("true"), default=True, nullable=False
    )
    usage_count: Mapped[int] = mapped_column(
        Integer, server_default=text("1"), default=1, nullable=False
    )
    citation_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    question_bank: Mapped[QuestionBank] = relationship(
        "QuestionBank",
        back_populates="questions",
        lazy="select",
    )

    __table_args__ = (
        Index("idx_questions_bank_id", "question_bank_id"),
        Index("idx_questions_bank_chapter", "question_bank_id", "chapter_index"),
        Index(
            "idx_questions_course_chapter_type",
            "course_id",
            "chapter_id",
            "question_type",
        ),
        Index(
            "idx_questions_course_type_diff",
            "course_id",
            "question_type",
            "difficulty",
        ),
        Index(
            "idx_questions_embedding_hnsw",
            "question_embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"question_embedding": "vector_cosine_ops"},
        ),
        CheckConstraint(
            "question_type IN ('multiple_choice', 'short_answer', 'essay')",
            name="ck_questions_type",
        ),
        CheckConstraint(
            "difficulty IN ('easy', 'medium', 'hard')",
            name="ck_questions_difficulty",
        ),
        CheckConstraint(
            "(question_type = 'multiple_choice' AND options IS NOT NULL AND jsonb_typeof(options) = 'array') OR "
            "(question_type IN ('short_answer', 'essay'))",
            name="ck_questions_options",
        ),
        CheckConstraint(
            "taxonomy_level IS NULL OR taxonomy_level IN ('recognition', 'comprehension', 'application', "
            "'advanced_application')",
            name="ck_questions_taxonomy_level",
        ),
        Index("idx_questions_creator_visible", "created_by", "is_visible_to_creator"),
    )


class QuestionBankItem(Base):
    """Many-to-many junction table linking question_banks and shared questions."""

    __tablename__ = "question_bank_items"

    bank_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("question_banks.id", ondelete="CASCADE"),
        primary_key=True,
    )
    question_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("questions.id", ondelete="CASCADE"),
        primary_key=True,
    )
    position: Mapped[int] = mapped_column(
        Integer, server_default=text("0"), default=0, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    bank: Mapped[QuestionBank] = relationship(
        "QuestionBank",
        back_populates="bank_items",
        lazy="select",
    )
    question: Mapped[Question] = relationship(
        "Question",
        lazy="raise",
    )

    __table_args__ = (
        Index("idx_question_bank_items_bank_pos", "bank_id", "position"),
        Index("idx_question_bank_items_question_id", "question_id"),
    )


class UserQuestionHistory(Base):
    """Tracks questions answered by a user to avoid immediate repetition when sampling."""

    __tablename__ = "user_question_history"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    question_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("questions.id", ondelete="CASCADE"),
        nullable=False,
    )
    answered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "question_id",
            name="uq_user_question_history_user_question",
        ),
        Index("idx_user_question_history_user_answered", "user_id", text("answered_at DESC")),
    )


__all__ = [
    "QuestionBank",
    "Question",
    "QuestionBankItem",
    "UserQuestionHistory",
]

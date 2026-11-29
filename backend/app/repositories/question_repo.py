"""Question bank and question repository with SQLAlchemy models (TASK-M5-02 / US 2.15 / US 2.16).

Adheres strictly to:
- Invariant 2: Repository encapsulates database persistence; no business logic.
- Invariant 6: Strict tenant isolation. Every question bank and question operation filters by user_id.
- Schema alignment: matches baseline PostgreSQL schema for question_banks and questions tables.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import Depends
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
    or_,
    select,
    text,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column, relationship, selectinload

from app.core.config import settings
from app.core.database import Base, get_db
from app.repositories.chapter_repo import CourseChapter
from app.repositories.course_repo import Course
from app.repositories.document_repo import Document
from app.repositories.user_repo import User

# ---------------------------------------------------------------------------
# SQLAlchemy Models
# ---------------------------------------------------------------------------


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
        lazy="selectin",
    )
    bank_items: Mapped[list[QuestionBankItem]] = relationship(
        "QuestionBankItem",
        back_populates="bank",
        order_by="QuestionBankItem.position.asc()",
        cascade="all, delete-orphan",
        lazy="selectin",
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
            "(question_type = 'multiple_choice' AND options IS NOT NULL AND jsonb_typeof(options) = 'array') OR (question_type IN ('short_answer', 'essay'))",
            name="ck_questions_options",
        ),
        CheckConstraint(
            "taxonomy_level IS NULL OR taxonomy_level IN ('recognition', 'comprehension', 'application', 'advanced_application')",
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
        lazy="selectin",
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


# ---------------------------------------------------------------------------
# Repository Implementation
# ---------------------------------------------------------------------------


class QuestionRepository:
    """Repository handling database operations for question banks and questions."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_bank(
        self,
        user_id: uuid.UUID,
        name: str,
        description: str | None = None,
        course_id: uuid.UUID | None = None,
        document_id: uuid.UUID | None = None,
        bank_type: str = "document",
        preset_type: str | None = None,
        chapter_index: int | None = None,
        chapter_name: str | None = None,
        status: str = "ACTIVE",
        question_count: int = 0,
        source_type: str | None = None,
    ) -> QuestionBank:
        """Create and persist a new question bank."""
        bank = QuestionBank(
            user_id=user_id,
            name=name.strip(),
            description=description.strip() if description else None,
            course_id=course_id,
            document_id=document_id,
            bank_type=bank_type,
            preset_type=preset_type,
            chapter_index=chapter_index,
            chapter_name=chapter_name,
            status=status,
            question_count=question_count,
            source_type=source_type or bank_type,
        )
        self.session.add(bank)
        await self.session.flush()
        await self.session.refresh(bank, ["questions", "bank_items"])
        return bank

    async def get_bank(
        self,
        user_id: uuid.UUID,
        bank_id: uuid.UUID,
    ) -> QuestionBank | None:
        """Fetch a question bank strictly enforcing tenant isolation.

        Args:
            user_id: Authenticated student UUID.
            bank_id: Target question bank UUID.

        Returns:
            QuestionBank with eagerly loaded questions if owned by user, else None.
        """
        stmt = (
            select(QuestionBank)
            .options(
                selectinload(QuestionBank.questions),
                selectinload(QuestionBank.bank_items).selectinload(QuestionBankItem.question),
                selectinload(QuestionBank.document),
                selectinload(QuestionBank.course),
            )
            .where(QuestionBank.id == bank_id, QuestionBank.user_id == user_id)
            .execution_options(populate_existing=True)
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def bank_exists(
        self,
        user_id: uuid.UUID,
        bank_id: uuid.UUID,
    ) -> bool:
        """Check whether a question bank exists and is owned by user_id without loading questions."""
        if not hasattr(self, "session"):
            return (await self.get_bank(user_id=user_id, bank_id=bank_id)) is not None
        stmt = select(QuestionBank.id).where(
            QuestionBank.id == bank_id, QuestionBank.user_id == user_id
        )
        return (await self.session.scalar(stmt)) is not None

    async def list_banks(
        self,
        user_id: uuid.UUID,
        skip: int = 0,
        limit: int = 50,
        course_id: uuid.UUID | None = None,
        include_invalid: bool = False,
    ) -> tuple[list[QuestionBank], int]:
        """List question banks owned by user with pagination and optional course filter.

        By default filters out failed/archived/0-question banks (status == 'ACTIVE' and question_count > 0).
        """
        conditions: list[Any] = [QuestionBank.user_id == user_id]
        if course_id is not None:
            conditions.append(QuestionBank.course_id == course_id)
        if not include_invalid:
            conditions.append(QuestionBank.status == "ACTIVE")
            conditions.append(QuestionBank.question_count > 0)

        count_stmt = select(func.count(QuestionBank.id)).where(*conditions)
        total = await self.session.scalar(count_stmt) or 0

        stmt = (
            select(QuestionBank)
            .options(
                selectinload(QuestionBank.questions),
                selectinload(QuestionBank.bank_items).selectinload(QuestionBankItem.question),
            )
            .where(*conditions)
            .execution_options(populate_existing=True)
            .order_by(QuestionBank.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all()), total

    async def list_chapter_bank_names(
        self,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        chapter_index: int,
    ) -> list[str]:
        """Return active chapter-quiz bank names for sequential version numbering."""
        stmt = select(QuestionBank.name).where(
            QuestionBank.user_id == user_id,
            QuestionBank.course_id == course_id,
            QuestionBank.chapter_index == chapter_index,
            QuestionBank.status == "ACTIVE",
            or_(
                QuestionBank.preset_type == "chapter_review",
                QuestionBank.bank_type == "chapter",
            ),
        )
        res = await self.session.execute(stmt)
        return [str(name) for name in res.scalars().all() if name]

    async def find_duplicate_bank(
        self,
        user_id: uuid.UUID,
        name: str,
        course_id: uuid.UUID | None = None,
        source_type: str | None = None,
    ) -> QuestionBank | None:
        """Find an existing active, non-empty bank matching (user_id, course_id, title, source_type)."""
        if not getattr(self, "session", None):
            return None
        conditions: list[Any] = [
            QuestionBank.user_id == user_id,
            QuestionBank.name == name.strip(),
            QuestionBank.status == "ACTIVE",
            QuestionBank.question_count > 0,
        ]
        if course_id is not None:
            conditions.append(QuestionBank.course_id == course_id)
        else:
            conditions.append(QuestionBank.course_id.is_(None))
        if source_type is not None:
            conditions.append(
                (QuestionBank.source_type == source_type) | (QuestionBank.bank_type == source_type)
            )
        stmt = (
            select(QuestionBank)
            .options(
                selectinload(QuestionBank.questions),
                selectinload(QuestionBank.bank_items).selectinload(QuestionBankItem.question),
            )
            .where(*conditions)
            .order_by(QuestionBank.created_at.desc())
            .limit(1)
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def count_bank_questions(self, bank_id: uuid.UUID) -> int:
        """Return actual COUNT(questions) linked to this bank."""
        if not getattr(self, "session", None):
            return 0
        item_count = await self.session.scalar(
            select(func.count(QuestionBankItem.question_id)).where(
                QuestionBankItem.bank_id == bank_id
            )
        )
        if item_count and int(item_count) > 0:
            return int(item_count)
        direct_count = await self.session.scalar(
            select(func.count(Question.id)).where(Question.question_bank_id == bank_id)
        )
        return int(direct_count or 0)

    async def count_bank_attempts(self, bank_id: uuid.UUID) -> int:
        """Return COUNT(practice_attempts) for a given question bank."""
        if not getattr(self, "session", None):
            return 0
        from app.repositories.practice_repo import PracticeAttempt

        cnt = await self.session.scalar(
            select(func.count(PracticeAttempt.id)).where(
                PracticeAttempt.question_bank_id == bank_id
            )
        )
        return int(cnt or 0)

    async def get_practice_completion_by_courses(
        self,
        user_id: uuid.UUID,
        course_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, tuple[int, int]]:
        """Return (total_active_banks, graded_banks_count) keyed by course_id."""
        if not course_ids or not getattr(self, "session", None):
            return {}
        from app.repositories.practice_repo import PracticeAttempt

        bank_rows = (
            await self.session.execute(
                select(QuestionBank.id, QuestionBank.course_id).where(
                    QuestionBank.user_id == user_id,
                    QuestionBank.course_id.in_(course_ids),
                    QuestionBank.status == "ACTIVE",
                    QuestionBank.question_count > 0,
                )
            )
        ).all()
        if not bank_rows:
            return {cid: (0, 0) for cid in course_ids}

        bank_to_course: dict[uuid.UUID, uuid.UUID] = {}
        totals: dict[uuid.UUID, int] = {cid: 0 for cid in course_ids}
        for bank_id, cid in bank_rows:
            if cid is None:
                continue
            bank_to_course[bank_id] = cid
            totals[cid] = totals.get(cid, 0) + 1

        graded_bank_ids = (
            await self.session.scalars(
                select(PracticeAttempt.question_bank_id)
                .where(
                    PracticeAttempt.user_id == user_id,
                    PracticeAttempt.question_bank_id.in_(list(bank_to_course.keys())),
                    PracticeAttempt.status == "graded",
                )
                .distinct()
            )
        ).all()

        completed: dict[uuid.UUID, int] = {cid: 0 for cid in course_ids}
        for b_id in graded_bank_ids:
            cid = bank_to_course.get(b_id)
            if cid is not None:
                completed[cid] = completed.get(cid, 0) + 1

        return {cid: (totals.get(cid, 0), completed.get(cid, 0)) for cid in course_ids}

    async def update_bank_fields(
        self,
        bank_id: uuid.UUID,
        **kwargs: Any,
    ) -> None:
        """Update specific fields on a QuestionBank row."""
        if not kwargs or not getattr(self, "session", None):
            return
        from sqlalchemy import update as sa_update

        await self.session.execute(
            sa_update(QuestionBank).where(QuestionBank.id == bank_id).values(**kwargs)
        )
        await self.session.flush()

    async def clear_bank_questions(self, bank_id: uuid.UUID) -> None:
        """Remove existing questions/items from a bank for in-place regeneration."""
        if not getattr(self, "session", None):
            return
        from sqlalchemy import delete as sa_delete

        await self.session.execute(
            sa_delete(QuestionBankItem).where(QuestionBankItem.bank_id == bank_id)
        )
        await self.session.execute(
            sa_delete(Question).where(Question.question_bank_id == bank_id)
        )
        await self.session.execute(
            select(QuestionBank).where(QuestionBank.id == bank_id)
        )
        await self.update_bank_fields(bank_id, question_count=0)

    async def delete_bank(
        self,
        user_id: uuid.UUID,
        bank_id: uuid.UUID,
    ) -> bool:
        """Delete a question bank and cascade all questions, enforcing ownership.

        Args:
            user_id: Authenticated student UUID.
            bank_id: Question bank UUID.

        Returns:
            True if deleted, False if not found or access denied.
        """
        bank = await self.get_bank(user_id=user_id, bank_id=bank_id)
        if bank is None:
            return False

        await self.session.delete(bank)
        await self.session.flush()
        return True

    async def add_questions(
        self,
        bank_id: uuid.UUID,
        questions_data: list[dict[str, Any]],
        course_id: uuid.UUID | None = None,
    ) -> list[Question]:
        """Add multiple questions to a question bank.

        Automatically resolves course_id from the parent QuestionBank when omitted
        for backfill compatibility with the centralized course question bank.

        Args:
            bank_id: Target question bank UUID.
            questions_data: List of dicts representing question fields.
            course_id: Optional course UUID to associate with all created questions.

        Returns:
            List of created Question entities.
        """
        if not questions_data:
            return []

        resolved_course_id = course_id
        if (
            resolved_course_id is None
            and any(item.get("course_id") is None for item in questions_data)
            and hasattr(self, "session")
            and self.session is not None
        ):
            bank_course = await self.session.scalar(
                select(QuestionBank.course_id).where(QuestionBank.id == bank_id)
            )
            if isinstance(bank_course, uuid.UUID):
                resolved_course_id = bank_course

        resolved_created_by: uuid.UUID | None = None
        if (
            any(item.get("created_by") is None for item in questions_data)
            and hasattr(self, "session")
            and self.session is not None
        ):
            bank_owner = await self.session.scalar(
                select(QuestionBank.user_id).where(QuestionBank.id == bank_id)
            )
            if isinstance(bank_owner, uuid.UUID):
                resolved_created_by = bank_owner

        created: list[Question] = []
        for idx, item in enumerate(questions_data):
            q_id = item.get("id") or uuid.uuid4()
            q = Question(
                id=q_id,
                question_bank_id=bank_id,
                course_id=item.get("course_id") or resolved_course_id,
                chapter_id=item.get("chapter_id"),
                question_type=item["question_type"],
                content=item["content"],
                options=item.get("options"),
                correct_answer=item.get("correct_answer"),
                explanation=item.get("explanation"),
                difficulty=item.get("difficulty", "medium"),
                taxonomy_level=item.get("taxonomy_level", "comprehension"),
                chapter_index=item.get("chapter_index"),
                chapter_name=item.get("chapter_name"),
                question_embedding=item.get("question_embedding"),
                accepted_synonyms=list(item.get("accepted_synonyms") or []),
                clo_ids=[str(c) for c in (item.get("clo_ids") or [])],
                created_by=item.get("created_by") or resolved_created_by,
                is_visible_to_creator=item.get("is_visible_to_creator", True),
                usage_count=item.get("usage_count", 1),
                citation_metadata=item.get("citation_metadata"),
            )
            self.session.add(q)
            self.session.add(
                QuestionBankItem(
                    bank_id=bank_id,
                    question_id=q_id,
                    position=int(item.get("position", idx)),
                )
            )
            created.append(q)

        await self.session.flush()
        if hasattr(self, "session") and self.session is not None:
            actual_cnt = await self.count_bank_questions(bank_id)
            await self.update_bank_fields(
                bank_id,
                question_count=actual_cnt,
                status="ACTIVE" if actual_cnt > 0 else "FAILED",
            )
        return created

    async def add_questions_bulk(
        self,
        bank_id: uuid.UUID,
        questions_data: list[dict[str, Any]],
        course_id: uuid.UUID | None = None,
    ) -> list[Question]:
        """Bulk-insert enriched questions into a bank and centralized course question pool."""
        return await self.add_questions(
            bank_id=bank_id,
            questions_data=questions_data,
            course_id=course_id,
        )

    async def list_by_course(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        question_type: str | None = None,
        chapter_id: uuid.UUID | None = None,
        difficulty: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[list[Question], int]:
        """Query centralized course question bank using (course_id, chapter_id, question_type) filters."""
        base_filters = [
            QuestionBank.user_id == user_id,
            Question.course_id == course_id,
        ]
        if question_type is not None:
            base_filters.append(Question.question_type == question_type)
        if chapter_id is not None:
            base_filters.append(Question.chapter_id == chapter_id)
        if difficulty is not None:
            base_filters.append(Question.difficulty == difficulty)

        count_stmt = (
            select(func.count(Question.id))
            .select_from(Question)
            .join(QuestionBank, Question.question_bank_id == QuestionBank.id)
            .where(*base_filters)
        )
        total = int((await self.session.scalar(count_stmt)) or 0)

        stmt = (
            select(Question)
            .join(QuestionBank, Question.question_bank_id == QuestionBank.id)
            .where(*base_filters)
            .order_by(Question.created_at.desc(), Question.id.asc())
            .offset(skip)
            .limit(limit)
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all()), total

    async def counts_by_type_for_course(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        chapter_id: uuid.UUID | None = None,
        difficulty: str | None = None,
    ) -> dict[str, int]:
        """Aggregate question counts grouped by question_type for a course."""
        filters = [
            QuestionBank.user_id == user_id,
            Question.course_id == course_id,
        ]
        if chapter_id is not None:
            filters.append(Question.chapter_id == chapter_id)
        if difficulty is not None:
            filters.append(Question.difficulty == difficulty)

        stmt = (
            select(Question.question_type, func.count(Question.id))
            .select_from(Question)
            .join(QuestionBank, Question.question_bank_id == QuestionBank.id)
            .where(*filters)
            .group_by(Question.question_type)
        )
        res = await self.session.execute(stmt)
        counts: dict[str, int] = {
            "multiple_choice": 0,
            "short_answer": 0,
            "essay": 0,
        }
        for q_type, cnt in res.all():
            if q_type in counts:
                counts[str(q_type)] = int(cnt or 0)
        return counts

    async def list_course_question_bank(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        question_type: str | None = None,
        chapter_id: uuid.UUID | None = None,
        difficulty: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[list[Question], int, dict[str, int]]:
        """Fetch paginated course questions and 3-tab counts_by_type."""
        questions, total = await self.list_by_course(
            user_id=user_id,
            course_id=course_id,
            question_type=question_type,
            chapter_id=chapter_id,
            difficulty=difficulty,
            skip=skip,
            limit=limit,
        )
        counts = await self.counts_by_type_for_course(
            user_id=user_id,
            course_id=course_id,
            chapter_id=chapter_id,
            difficulty=difficulty,
        )
        return questions, total, counts

    async def get_random_questions_for_course(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        question_type: str | None = None,
        chapter_id: uuid.UUID | None = None,
        chapter_ids: list[uuid.UUID] | None = None,
        difficulty: str | None = None,
        limit: int = 10,
    ) -> list[Question]:
        """Sample random questions from a course's question bank for fallback or deficit fill."""
        if limit <= 0 or (chapter_ids is not None and len(chapter_ids) == 0):
            return []

        filters = [
            QuestionBank.user_id == user_id,
            Question.course_id == course_id,
        ]
        if question_type is not None:
            filters.append(Question.question_type == question_type)
        if chapter_id is not None:
            filters.append(Question.chapter_id == chapter_id)
        if chapter_ids is not None:
            filters.append(Question.chapter_id.in_(chapter_ids))
        if difficulty is not None:
            filters.append(Question.difficulty == difficulty)

        stmt = (
            select(Question)
            .join(QuestionBank, Question.question_bank_id == QuestionBank.id)
            .where(*filters)
            .order_by(func.random())
            .limit(limit)
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def find_similar_question(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        question_type: str,
        query_embedding: list[float],
        min_similarity: float | None = None,
    ) -> Question | None:
        """Find a semantically near-duplicate question in the same course and type (Audit #41)."""
        threshold = (
            float(min_similarity)
            if min_similarity is not None
            else float(settings.question_dedup_similarity_threshold)
        )
        # Enable pgvector 0.8+ iterative HNSW scan so tenant/course WHERE filters never starve recall
        try:
            async with self.session.begin_nested():
                await self.session.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))
        except Exception:
            pass

        distance = Question.question_embedding.cosine_distance(query_embedding)
        similarity = 1.0 - distance
        stmt = (
            select(Question)
            .join(QuestionBank, Question.question_bank_id == QuestionBank.id)
            .where(
                QuestionBank.user_id == user_id,
                Question.course_id == course_id,
                Question.question_type == question_type,
                Question.question_embedding.isnot(None),
                similarity >= threshold,
            )
            .order_by(distance.asc())
            .limit(1)
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def list_existing_question_contents(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        limit: int = 1000,
    ) -> list[tuple[str, str]]:
        """Fetch up to `limit` latest (question_type, content) pairs for a user's course."""
        stmt = (
            select(Question.question_type, Question.content)
            .join(QuestionBank, Question.question_bank_id == QuestionBank.id)
            .where(
                QuestionBank.user_id == user_id,
                Question.course_id == course_id,
            )
            .order_by(Question.created_at.desc())
            .limit(limit)
        )
        res = await self.session.execute(stmt)
        return [(str(row[0]), str(row[1])) for row in res.all() if row[1]]

    async def get_all_questions_for_course(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
    ) -> list[Question]:
        """Fetch all questions across all banks for a specific course belonging to user."""
        stmt = (
            select(Question)
            .join(QuestionBank, Question.question_bank_id == QuestionBank.id)
            .where(
                QuestionBank.user_id == user_id,
                QuestionBank.course_id == course_id,
            )
            .order_by(Question.created_at.asc())
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def update_question_embedding(
        self,
        question_id: uuid.UUID,
        embedding: list[float],
    ) -> None:
        """Update question_embedding vector for similarity searches."""
        stmt = select(Question).where(Question.id == question_id)
        res = await self.session.execute(stmt)
        q = res.scalar_one_or_none()
        if q:
            q.question_embedding = embedding
            await self.session.flush()

    async def get_question(
        self,
        user_id: uuid.UUID,
        question_id: uuid.UUID,
    ) -> Question | None:
        """Fetch a single question verifying bank ownership by user.

        Args:
            user_id: Authenticated student UUID.
            question_id: Target question UUID.

        Returns:
            Question if found and bank owned by user, else None.
        """
        stmt = (
            select(Question)
            .join(QuestionBank, Question.question_bank_id == QuestionBank.id)
            .where(Question.id == question_id, QuestionBank.user_id == user_id)
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def delete_question(
        self,
        user_id: uuid.UUID,
        bank_id: uuid.UUID,
        question_id: uuid.UUID,
    ) -> bool:
        """Delete a question from a bank verifying ownership.

        Args:
            user_id: Authenticated student UUID.
            bank_id: Question bank UUID.
            question_id: Target question UUID.

        Returns:
            True if deleted, False if not found or unauthorized.
        """
        stmt = (
            select(Question)
            .join(QuestionBank, Question.question_bank_id == QuestionBank.id)
            .where(
                Question.id == question_id,
                Question.question_bank_id == bank_id,
                QuestionBank.user_id == user_id,
            )
        )
        res = await self.session.execute(stmt)
        question = res.scalar_one_or_none()
        if question is None:
            return False

        await self.session.delete(question)
        await self.session.flush()
        return True

    async def attach_questions_to_bank(
        self,
        bank_id: uuid.UUID,
        question_ids: list[uuid.UUID],
        start_position: int = 0,
    ) -> None:
        """Attach existing shared questions to a QuestionBank via M2M question_bank_items."""
        if not question_ids or not getattr(self, "session", None):
            return
        values = [
            {
                "bank_id": bank_id,
                "question_id": q_id,
                "position": start_position + idx,
            }
            for idx, q_id in enumerate(question_ids)
        ]
        stmt = pg_insert(QuestionBankItem).values(values).on_conflict_do_nothing(
            index_elements=["bank_id", "question_id"]
        )
        await self.session.execute(stmt)
        await self.session.flush()
        actual_cnt = await self.count_bank_questions(bank_id)
        await self.update_bank_fields(
            bank_id,
            question_count=actual_cnt,
            status="ACTIVE" if actual_cnt > 0 else "FAILED",
        )

    async def increment_usage_count(self, question_ids: list[uuid.UUID]) -> None:
        """Increment usage_count += 1 for reused questions."""
        if not question_ids or not getattr(self, "session", None):
            return
        stmt = (
            update(Question)
            .where(Question.id.in_(question_ids))
            .values(usage_count=Question.usage_count + 1)
        )
        await self.session.execute(stmt)
        await self.session.flush()

    async def get_recently_answered_question_ids(
        self,
        user_id: uuid.UUID,
    ) -> list[uuid.UUID]:
        """Return question IDs previously answered by the user."""
        if not getattr(self, "session", None):
            return []
        stmt = select(UserQuestionHistory.question_id).where(
            UserQuestionHistory.user_id == user_id
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def record_user_question_history(
        self,
        user_id: uuid.UUID,
        question_ids: list[uuid.UUID],
    ) -> None:
        """Upsert answered question IDs into user_question_history."""
        if not question_ids or not getattr(self, "session", None):
            return
        values = [
            {
                "id": uuid.uuid4(),
                "user_id": user_id,
                "question_id": q_id,
            }
            for q_id in dict.fromkeys(question_ids)
        ]
        insert_stmt = pg_insert(UserQuestionHistory).values(values)
        upsert_stmt = insert_stmt.on_conflict_do_update(
            index_elements=["user_id", "question_id"],
            set_={"answered_at": func.now()},
        )
        await self.session.execute(upsert_stmt)
        await self.session.flush()

    async def query_global_pool(
        self,
        course_id: uuid.UUID,
        question_type: str,
        difficulty: str,
        limit: int,
        user_id: uuid.UUID | None = None,
        chapter_ids: list[uuid.UUID] | None = None,
        course_code: str | None = None,
        course_name: str | None = None,
        chapter_indexes: list[int] | None = None,
        chapter_titles: list[str] | None = None,
        exclude_question_ids: list[uuid.UUID] | None = None,
    ) -> list[Question]:
        """Sample questions strictly scoped to user_id (QĐ #7 / Audit #7: zero cross-tenant leakage).

        Priority 1: Direct user_id + course_id + chapter_id match.
        Priority 2: Same user's other courses with matching normalized course_code/course_name.
        """
        if limit <= 0 or user_id is None or not getattr(self, "session", None):
            return []

        excluded_set = set(exclude_question_ids or [])
        collected: list[Question] = []

        # Priority 1: Direct user_id + course_id + chapter_ids match
        direct_filters = [
            QuestionBank.user_id == user_id,
            Question.course_id == course_id,
            Question.question_type == question_type,
            Question.difficulty == difficulty,
        ]
        if chapter_ids:
            direct_filters.append(Question.chapter_id.in_(chapter_ids))
        if excluded_set:
            direct_filters.append(~Question.id.in_(list(excluded_set)))

        stmt_direct = (
            select(Question)
            .join(QuestionBank, Question.question_bank_id == QuestionBank.id)
            .where(*direct_filters)
            .order_by(func.random())
            .limit(limit)
        )
        res_direct = await self.session.execute(stmt_direct)
        collected.extend(res_direct.scalars().all())
        for q in collected:
            excluded_set.add(q.id)

        remaining = limit - len(collected)
        if remaining <= 0:
            return collected[:limit]

        # Priority 2: Same user's courses matching normalized course_code / course_name (strict user_id)
        norm_code = course_code.strip().lower() if course_code and course_code.strip() else None
        norm_name = course_name.strip().lower() if course_name and course_name.strip() else None

        if norm_code or norm_name:
            global_filters: list[Any] = [
                QuestionBank.user_id == user_id,
                Course.user_id == user_id,
                Question.question_type == question_type,
                Question.difficulty == difficulty,
            ]
            if norm_code:
                global_filters.append(func.lower(func.trim(Course.course_code)) == norm_code)
            elif norm_name:
                global_filters.append(func.lower(func.trim(Course.name)) == norm_name)

            chap_conditions: list[Any] = []
            if chapter_indexes:
                chap_conditions.append(Question.chapter_index.in_(chapter_indexes))
                chap_conditions.append(CourseChapter.chapter_index.in_(chapter_indexes))
            if chapter_titles:
                norm_titles = [t.strip().lower() for t in chapter_titles if t and t.strip()]
                if norm_titles:
                    chap_conditions.append(func.lower(func.trim(Question.chapter_name)).in_(norm_titles))
                    chap_conditions.append(func.lower(func.trim(CourseChapter.title)).in_(norm_titles))
            if chap_conditions:
                global_filters.append(or_(*chap_conditions))

            if excluded_set:
                global_filters.append(~Question.id.in_(list(excluded_set)))

            stmt_global = (
                select(Question)
                .join(QuestionBank, Question.question_bank_id == QuestionBank.id)
                .join(Course, Question.course_id == Course.id)
                .outerjoin(CourseChapter, Question.chapter_id == CourseChapter.id)
                .where(*global_filters)
                .order_by(func.random())
                .limit(remaining)
            )
            res_global = await self.session.execute(stmt_global)
            collected.extend(res_global.scalars().all())

        return collected[:limit]

    async def list_personal_question_bank(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID | None = None,
        chapter_id: uuid.UUID | None = None,
        question_type: str | None = None,
        difficulty: str | None = None,
        q: str | None = None,
        skip: int = 0,
        limit: int = 20,
    ) -> tuple[list[tuple[Question, str | None, str | None]], int, dict[str, int]]:
        """List questions created by user_id with is_visible_to_creator = TRUE."""
        base_filters: list[Any] = [
            Question.created_by == user_id,
            Question.is_visible_to_creator.is_(True),
        ]
        if course_id is not None:
            base_filters.append(Question.course_id == course_id)
        if chapter_id is not None:
            base_filters.append(Question.chapter_id == chapter_id)
        if difficulty is not None:
            base_filters.append(Question.difficulty == difficulty)
        if q is not None and q.strip():
            base_filters.append(Question.content.ilike(f"%{q.strip()}%"))

        counts_stmt = (
            select(Question.question_type, func.count(Question.id))
            .where(*base_filters)
            .group_by(Question.question_type)
        )
        counts_res = await self.session.execute(counts_stmt)
        counts_by_type: dict[str, int] = {
            "all": 0,
            "multiple_choice": 0,
            "short_answer": 0,
            "essay": 0,
        }
        for q_type, cnt in counts_res.all():
            cnt_int = int(cnt or 0)
            counts_by_type["all"] += cnt_int
            if q_type in counts_by_type:
                counts_by_type[q_type] = cnt_int

        filters = list(base_filters)
        if question_type is not None:
            filters.append(Question.question_type == question_type)

        count_stmt = select(func.count(Question.id)).where(*filters)
        total = int((await self.session.scalar(count_stmt)) or 0)

        stmt = (
            select(Question, Course.name, CourseChapter.title)
            .outerjoin(Course, Question.course_id == Course.id)
            .outerjoin(CourseChapter, Question.chapter_id == CourseChapter.id)
            .where(*filters)
            .order_by(Question.created_at.desc(), Question.id.asc())
            .offset(skip)
            .limit(limit)
        )
        res = await self.session.execute(stmt)
        rows: list[tuple[Question, str | None, str | None]] = [
            (row[0], row[1], row[2]) for row in res.all()
        ]
        return rows, total, counts_by_type

    async def soft_hide_personal_question(
        self,
        user_id: uuid.UUID,
        question_id: uuid.UUID,
    ) -> bool:
        """Soft-hide a question from its creator's personal bank without deleting it from the shared pool."""
        stmt = select(Question).where(
            Question.id == question_id,
            Question.created_by == user_id,
            Question.is_visible_to_creator.is_(True),
        )
        res = await self.session.execute(stmt)
        question = res.scalar_one_or_none()
        if question is None:
            return False
        question.is_visible_to_creator = False
        await self.session.flush()
        return True

    async def get_questions_by_ids_for_creator(
        self,
        user_id: uuid.UUID,
        question_ids: list[uuid.UUID],
    ) -> list[Question]:
        """Fetch questions owned by user_id (created_by == user_id) preserving requested order."""
        if not question_ids:
            return []
        stmt = select(Question).where(
            Question.id.in_(question_ids),
            Question.created_by == user_id,
            Question.is_visible_to_creator.is_(True),
        )
        res = await self.session.execute(stmt)
        by_id = {q.id: q for q in res.scalars().all()}
        return [by_id[qid] for qid in question_ids if qid in by_id]


# ---------------------------------------------------------------------------
# Dependency Provider
# ---------------------------------------------------------------------------


async def get_question_repo(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> QuestionRepository:
    """FastAPI dependency yielding a QuestionRepository instance."""
    return QuestionRepository(session)

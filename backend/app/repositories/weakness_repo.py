"""Repository & ORM model for User Weakness Profiles (YC 9).

Strictly enforces Invariant 6 (Tenant Isolation): every query filters by user_id.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    delete,
    func,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, get_db
from app.repositories.chapter_repo import CourseChapter
from app.repositories.clo_repo import CourseCLO
from app.repositories.practice_repo import PracticeAnswerResult, PracticeAttempt
from app.repositories.question_repo import Question, QuestionBank


class UserWeaknessProfile(Base):
    """Persisted weighted mastery/weakness state per (user, course, chapter, clo)."""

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
    weighted_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    questions_answered: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_weak: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    last_attempt_at: Mapped[datetime | None] = mapped_column(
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

    __table_args__ = (
        Index("idx_user_weakness_user_course_weak", "user_id", "course_id", "is_weak"),
        Index("idx_user_weakness_lookup", "user_id", "course_id", "chapter_id", "clo_id"),
        CheckConstraint(
            "weighted_score >= 0.0 AND weighted_score <= 1.0",
            name="ck_user_weakness_score_bounds",
        ),
        CheckConstraint(
            "questions_answered >= 0",
            name="ck_user_weakness_questions_answered",
        ),
    )


class WeaknessRepository:
    """Data access layer for weakness history aggregation and profile persistence."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def fetch_graded_answer_rows(
        self,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch all graded practice answer rows across chapter quizzes, midterms, and finals."""
        stmt = (
            select(
                PracticeAnswerResult.score,
                PracticeAnswerResult.max_score,
                PracticeAnswerResult.graded_at,
                PracticeAttempt.id.label("attempt_id"),
                PracticeAttempt.graded_at.label("attempt_graded_at"),
                Question.id.label("question_id"),
                Question.course_id.label("question_course_id"),
                Question.chapter_id.label("chapter_id"),
                Question.chapter_index.label("chapter_index"),
                Question.chapter_name.label("chapter_name"),
                Question.clo_ids.label("clo_ids"),
                QuestionBank.course_id.label("bank_course_id"),
                QuestionBank.preset_type.label("preset_type"),
            )
            .join(PracticeAttempt, PracticeAnswerResult.attempt_id == PracticeAttempt.id)
            .join(Question, PracticeAnswerResult.question_id == Question.id)
            .join(QuestionBank, PracticeAttempt.question_bank_id == QuestionBank.id)
            .where(
                PracticeAttempt.user_id == user_id,
                PracticeAttempt.status == "graded",
                PracticeAnswerResult.score.is_not(None),
                PracticeAnswerResult.max_score.is_not(None),
                PracticeAnswerResult.max_score > 0,
            )
            .order_by(
                func.coalesce(PracticeAnswerResult.graded_at, PracticeAttempt.graded_at).desc()
            )
        )
        if course_id is not None:
            stmt = stmt.where(
                (Question.course_id == course_id) | (QuestionBank.course_id == course_id)
            )

        rows = (await self.session.execute(stmt)).all()
        results: list[dict[str, Any]] = []
        for r in rows:
            resolved_course_id = r.question_course_id or r.bank_course_id
            if resolved_course_id is None:
                continue
            results.append(
                {
                    "score": float(r.score or 0.0),
                    "max_score": float(r.max_score or 1.0),
                    "graded_at": r.graded_at or r.attempt_graded_at or datetime.now(UTC),
                    "attempt_id": r.attempt_id,
                    "question_id": r.question_id,
                    "course_id": resolved_course_id,
                    "chapter_id": r.chapter_id,
                    "chapter_index": r.chapter_index,
                    "chapter_name": r.chapter_name,
                    "clo_ids": list(r.clo_ids or []) if isinstance(r.clo_ids, list) else [],
                    "preset_type": str(r.preset_type or "custom").lower(),
                }
            )
        return results

    async def get_existing_profiles(
        self,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID | None = None,
        only_weak: bool = False,
    ) -> list[UserWeaknessProfile]:
        """List persisted weakness profiles scoped to user_id."""
        stmt = select(UserWeaknessProfile).where(UserWeaknessProfile.user_id == user_id)
        if course_id is not None:
            stmt = stmt.where(UserWeaknessProfile.course_id == course_id)
        if only_weak:
            stmt = stmt.where(UserWeaknessProfile.is_weak.is_(True))
        stmt = stmt.order_by(UserWeaknessProfile.weighted_score.asc())
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def replace_course_profiles(
        self,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        profiles: list[dict[str, Any]],
    ) -> list[UserWeaknessProfile]:
        """Atomically replace weakness profiles for a user's course."""
        await self.session.execute(
            delete(UserWeaknessProfile).where(
                UserWeaknessProfile.user_id == user_id,
                UserWeaknessProfile.course_id == course_id,
            )
        )
        created: list[UserWeaknessProfile] = []
        for p in profiles:
            row = UserWeaknessProfile(
                user_id=user_id,
                course_id=course_id,
                chapter_id=p.get("chapter_id"),
                clo_id=p.get("clo_id"),
                topic_name=p.get("topic_name"),
                weighted_score=max(0.0, min(1.0, float(p.get("weighted_score", 0.0)))),
                questions_answered=max(0, int(p.get("questions_answered", 0))),
                is_weak=bool(p.get("is_weak", False)),
                last_attempt_at=p.get("last_attempt_at"),
            )
            self.session.add(row)
            created.append(row)
        await self.session.flush()
        return created

    async def get_chapter_and_clo_metadata(
        self,
        *,
        course_id: uuid.UUID,
    ) -> tuple[dict[uuid.UUID, CourseChapter], dict[uuid.UUID, CourseCLO]]:
        """Fetch course chapter and CLO maps for labeling and link generation."""
        ch_res = await self.session.execute(
            select(CourseChapter).where(CourseChapter.course_id == course_id)
        )
        chapters = {c.id: c for c in ch_res.scalars().all()}

        clo_res = await self.session.execute(
            select(CourseCLO).where(CourseCLO.course_id == course_id)
        )
        clos = {c.id: c for c in clo_res.scalars().all()}
        return chapters, clos


async def get_weakness_repo(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> WeaknessRepository:
    return WeaknessRepository(session=session)

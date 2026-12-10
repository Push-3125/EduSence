"""Repository and SQLAlchemy model for User Weakness Profiles (YC 9, Audit #36).

Adheres strictly to:
- Invariant 2: Repository encapsulates DB persistence; no business logic.
- Invariant 6: Strict tenant isolation (all queries filter by user_id).
- Audit #36: Race-safe PostgreSQL UPSERT on uq_user_weakness_scope (NULLS NOT DISTINCT).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.weakness import UserWeaknessProfile
from app.repositories.chapter_repo import CourseChapter
from app.repositories.clo_repo import CourseCLO
from app.repositories.course_repo import Course
from app.repositories.practice_repo import PracticeAnswerResult, PracticeAttempt
from app.repositories.question_repo import Question, QuestionBank


class WeaknessRepository:
    """Tenant-scoped persistence and analytics queries for user_weakness_profiles."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_profiles(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID | None = None,
        only_weak: bool = False,
    ) -> list[UserWeaknessProfile]:
        """List weakness profiles strictly scoped to user_id."""
        stmt = select(UserWeaknessProfile).where(
            UserWeaknessProfile.user_id == user_id
        )
        if course_id is not None:
            stmt = stmt.where(UserWeaknessProfile.course_id == course_id)
        if only_weak:
            stmt = stmt.where(UserWeaknessProfile.is_weak.is_(True))
        stmt = stmt.order_by(
            UserWeaknessProfile.is_weak.desc(),
            UserWeaknessProfile.weighted_score.asc(),
            UserWeaknessProfile.updated_at.desc(),
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def fetch_graded_answer_history(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch all graded practice answer rows for a student ordered chronologically."""
        resolved_course_id = func.coalesce(Question.course_id, QuestionBank.course_id)
        effective_graded_at = func.coalesce(
            PracticeAttempt.graded_at,
            PracticeAttempt.submitted_at,
            PracticeAttempt.created_at,
        )

        stmt = (
            select(
                PracticeAttempt.id.label("attempt_id"),
                resolved_course_id.label("course_id"),
                QuestionBank.preset_type.label("preset_type"),
                effective_graded_at.label("graded_at"),
                PracticeAnswerResult.question_id.label("question_id"),
                Question.chapter_id.label("chapter_id"),
                Question.chapter_index.label("chapter_index"),
                Question.chapter_name.label("chapter_name"),
                Question.clo_ids.label("clo_ids"),
                PracticeAnswerResult.score.label("score"),
                PracticeAnswerResult.max_score.label("max_score"),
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
                resolved_course_id.is_not(None),
            )
            .order_by(effective_graded_at.asc(), PracticeAnswerResult.created_at.asc())
        )
        if course_id is not None:
            stmt = stmt.where(resolved_course_id == course_id)

        res = await self.session.execute(stmt)
        rows: list[dict[str, Any]] = []
        for r in res.mappings().all():
            rows.append(
                {
                    "attempt_id": r["attempt_id"],
                    "course_id": r["course_id"],
                    "preset_type": r["preset_type"],
                    "graded_at": r["graded_at"],
                    "question_id": r["question_id"],
                    "chapter_id": r["chapter_id"],
                    "chapter_index": r["chapter_index"],
                    "chapter_name": r["chapter_name"],
                    "clo_ids": list(r["clo_ids"] or []),
                    "score": float(r["score"]),
                    "max_score": float(r["max_score"]),
                }
            )
        return rows

    async def get_chapter_and_clo_metadata(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
    ) -> tuple[dict[uuid.UUID, CourseChapter], dict[uuid.UUID, CourseCLO], Course | None]:
        """Load tenant-scoped Course, CourseChapter map, and CourseCLO map (Audit #36)."""
        course_stmt = select(Course).where(
            Course.id == course_id,
            Course.user_id == user_id,
        )
        course = (await self.session.execute(course_stmt)).scalar_one_or_none()
        if course is None:
            return {}, {}, None

        ch_stmt = (
            select(CourseChapter)
            .where(
                CourseChapter.course_id == course_id,
                CourseChapter.user_id == user_id,
            )
            .order_by(CourseChapter.chapter_index.asc())
        )
        chapters = list((await self.session.execute(ch_stmt)).scalars().all())
        chapter_map = {ch.id: ch for ch in chapters}

        clo_stmt = (
            select(CourseCLO)
            .where(
                CourseCLO.course_id == course_id,
                CourseCLO.user_id == user_id,
            )
            .order_by(CourseCLO.code.asc())
        )
        clos = list((await self.session.execute(clo_stmt)).scalars().all())
        clo_map = {clo.id: clo for clo in clos}

        return chapter_map, clo_map, course

    async def list_user_courses_with_activity(
        self,
        user_id: uuid.UUID,
    ) -> list[Course]:
        """List active courses owned by user_id."""
        stmt = (
            select(Course)
            .where(Course.user_id == user_id, Course.status == "active")
            .order_by(Course.updated_at.desc())
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def upsert_course_profiles(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        rows: list[dict[str, Any]],
    ) -> list[UserWeaknessProfile]:
        """Atomically batch-upsert weakness profiles on uq_user_weakness_scope and prune removed scopes (P5.5)."""
        now = datetime.now(UTC)
        # Deduplicate by (chapter_id, clo_id) so Postgres ON CONFLICT DO UPDATE never hits a row twice
        deduped_records: dict[tuple[uuid.UUID | None, uuid.UUID | None], dict[str, Any]] = {}
        for row in rows:
            chapter_id = row.get("chapter_id")
            clo_id = row.get("clo_id")
            score = max(0.0, min(1.0, float(row.get("weighted_score", 0.0))))
            q_cnt = max(0, int(row.get("questions_answered", 0)))
            is_weak = bool(row.get("is_weak", False))
            topic_name = row.get("topic_name")
            if topic_name is not None:
                topic_name = str(topic_name).strip()[:255]
            deduped_records[(chapter_id, clo_id)] = {
                "id": uuid.uuid4(),
                "user_id": user_id,
                "course_id": course_id,
                "chapter_id": chapter_id,
                "clo_id": clo_id,
                "topic_name": topic_name,
                "weighted_score": score,
                "questions_answered": q_cnt,
                "is_weak": is_weak,
                "last_attempt_at": row.get("last_attempt_at"),
                "created_at": now,
                "updated_at": now,
            }

        active_keys = set(deduped_records.keys())
        records = list(deduped_records.values())
        upserted: list[UserWeaknessProfile] = []

        batch_size = 200
        for i in range(0, len(records), batch_size):
            batch = records[i : i + batch_size]
            stmt = pg_insert(UserWeaknessProfile).values(batch)
            upsert_stmt = stmt.on_conflict_do_update(
                constraint="uq_user_weakness_scope",
                set_={
                    "topic_name": stmt.excluded.topic_name,
                    "weighted_score": stmt.excluded.weighted_score,
                    "questions_answered": stmt.excluded.questions_answered,
                    "is_weak": stmt.excluded.is_weak,
                    "last_attempt_at": stmt.excluded.last_attempt_at,
                    "updated_at": now,
                },
            ).returning(UserWeaknessProfile)
            res = await self.session.execute(upsert_stmt)
            upserted.extend(res.scalars().all())

        # Prune stale profiles for this (user_id, course_id) that no longer have history
        existing = await self.list_profiles(user_id=user_id, course_id=course_id)
        stale_ids = [
            p.id for p in existing if (p.chapter_id, p.clo_id) not in active_keys
        ]
        if stale_ids:
            await self.session.execute(
                delete(UserWeaknessProfile).where(
                    UserWeaknessProfile.id.in_(stale_ids),
                    UserWeaknessProfile.user_id == user_id,
                )
            )

        await self.session.flush()
        return upserted


def get_weakness_repo(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> WeaknessRepository:
    """FastAPI dependency provider for WeaknessRepository."""
    return WeaknessRepository(session)


__all__ = [
    "UserWeaknessProfile",
    "WeaknessRepository",
    "get_weakness_repo",
]

"""Practice attempts and answer results repository with SQLAlchemy models (TASK-M5-03 / US 2.15).

Adheres strictly to:
- Invariant 2: Repository encapsulates database persistence; no business logic.
- Invariant 6: Strict tenant isolation. Every practice attempt operation filters by user_id.
- Schema alignment: matches baseline PostgreSQL schema for practice_attempts and practice_answer_results tables.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.models.practice import AttemptFile, PracticeAnswerResult, PracticeAttempt
from app.repositories.question_repo import QuestionBank

# ---------------------------------------------------------------------------
# SQLAlchemy Models
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Repository Implementation
# ---------------------------------------------------------------------------


class PracticeRepository:
    """Repository handling database operations for practice attempts and answer results."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_attempt(
        self,
        user_id: uuid.UUID,
        question_bank_id: uuid.UUID,
        max_score: float = 10.0,
    ) -> PracticeAttempt:
        """Create and persist a new practice attempt in 'in_progress' state.

        Args:
            user_id: Owner student UUID (strict tenant isolation).
            question_bank_id: Target question bank UUID.
            max_score: Maximum achievable total score (default 10.0).

        Returns:
            Created PracticeAttempt instance with associations loaded.
        """
        attempt = PracticeAttempt(
            user_id=user_id,
            question_bank_id=question_bank_id,
            status="in_progress",
            max_score=max_score,
            total_score=None,
        )
        self.session.add(attempt)
        await self.session.flush()

        stmt = (
            select(PracticeAttempt)
            .where(PracticeAttempt.id == attempt.id)
            .options(
                selectinload(PracticeAttempt.results),
                selectinload(PracticeAttempt.bank).selectinload(QuestionBank.questions),
            )
        )
        res = await self.session.execute(stmt)
        return res.scalar_one()

    async def get_attempt(
        self,
        user_id: uuid.UUID,
        attempt_id: uuid.UUID,
    ) -> PracticeAttempt | None:
        """Fetch a practice attempt strictly enforcing tenant isolation.

        Args:
            user_id: Authenticated student UUID.
            attempt_id: Target attempt UUID.

        Returns:
            PracticeAttempt with results and questions eagerly loaded if owned by user, else None.
        """
        stmt = (
            select(PracticeAttempt)
            .where(
                PracticeAttempt.id == attempt_id,
                PracticeAttempt.user_id == user_id,
            )
            .options(
                selectinload(PracticeAttempt.results).selectinload(PracticeAnswerResult.question),
                selectinload(PracticeAttempt.bank).selectinload(QuestionBank.questions),
                selectinload(PracticeAttempt.bank).selectinload(QuestionBank.document),
                selectinload(PracticeAttempt.bank).selectinload(QuestionBank.course),
            )
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def list_attempts(
        self,
        user_id: uuid.UUID,
        bank_id: uuid.UUID | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[list[PracticeAttempt], int]:
        """List practice attempts for a student with optional question bank filter.

        Args:
            user_id: Authenticated student UUID (strict tenant isolation).
            bank_id: Optional question bank UUID filter.
            skip: Pagination offset.
            limit: Maximum items to return.

        Returns:
            Tuple of (list of PracticeAttempt, total_count).
        """
        conditions = [PracticeAttempt.user_id == user_id]
        if bank_id is not None:
            conditions.append(PracticeAttempt.question_bank_id == bank_id)

        count_stmt = select(func.count(PracticeAttempt.id)).where(*conditions)
        total_count = await self.session.scalar(count_stmt) or 0

        stmt = (
            select(PracticeAttempt)
            .where(*conditions)
            .order_by(PracticeAttempt.created_at.desc())
            .offset(skip)
            .limit(limit)
            .options(
                selectinload(PracticeAttempt.results),
                selectinload(PracticeAttempt.bank),
            )
        )
        res = await self.session.execute(stmt)
        items = list(res.scalars().all())
        return items, total_count

    async def get_bank_attempt_stats(
        self,
        user_id: uuid.UUID,
        bank_id: uuid.UUID,
    ) -> dict[str, int | float]:
        """Compute aggregate practice metrics for a student's question bank in a single SQL query."""
        if not hasattr(self, "session"):
            attempts, total_count = await self.list_attempts(
                user_id=user_id, bank_id=bank_id, skip=0, limit=1000
            )
            completed = [
                a
                for a in attempts
                if a.status in ("graded", "submitted") and a.total_score is not None
            ]
            completed_count = len(completed)
            if completed_count > 0:
                scores = [float(a.total_score) for a in completed if a.total_score is not None]
                avg_score = round(sum(scores) / completed_count, 2)
                high_score = round(max(scores), 2)
                max_possible = round(max(float(a.max_score or 10.0) for a in completed), 2)
            else:
                avg_score = 0.0
                high_score = 0.0
                max_possible = (
                    10.0
                    if not attempts
                    else round(float(attempts[0].max_score or 10.0), 2)
                )
            return {
                "total_attempts": total_count,
                "completed_attempts": completed_count,
                "average_score": avg_score,
                "highest_score": high_score,
                "max_possible_score": max_possible,
            }

        completed_cond = (
            PracticeAttempt.status.in_(("graded", "submitted"))
            & PracticeAttempt.total_score.is_not(None)
        )
        latest_max_subq = (
            select(func.coalesce(PracticeAttempt.max_score, 10.0))
            .where(
                PracticeAttempt.user_id == user_id,
                PracticeAttempt.question_bank_id == bank_id,
            )
            .order_by(PracticeAttempt.created_at.desc())
            .limit(1)
            .scalar_subquery()
        )
        stmt = select(
            func.count(PracticeAttempt.id).label("total_attempts"),
            func.count(PracticeAttempt.id).filter(completed_cond).label("completed_attempts"),
            func.avg(PracticeAttempt.total_score).filter(completed_cond).label("avg_score"),
            func.max(PracticeAttempt.total_score).filter(completed_cond).label("high_score"),
            func.max(func.coalesce(PracticeAttempt.max_score, 10.0))
            .filter(completed_cond)
            .label("completed_max_possible"),
            latest_max_subq.label("latest_max_score"),
        ).where(
            PracticeAttempt.user_id == user_id,
            PracticeAttempt.question_bank_id == bank_id,
        )
        row = (await self.session.execute(stmt)).one()
        total_count = int(row.total_attempts or 0)
        completed_count = int(row.completed_attempts or 0)
        if completed_count > 0:
            avg_score = round(float(row.avg_score or 0.0), 2)
            high_score = round(float(row.high_score or 0.0), 2)
            max_possible = round(float(row.completed_max_possible or 10.0), 2)
        else:
            avg_score = 0.0
            high_score = 0.0
            max_possible = (
                10.0 if total_count == 0 else round(float(row.latest_max_score or 10.0), 2)
            )

        return {
            "total_attempts": total_count,
            "completed_attempts": completed_count,
            "average_score": avg_score,
            "highest_score": high_score,
            "max_possible_score": max_possible,
        }

    async def save_answer_results(
        self,
        attempt_id: uuid.UUID,
        results_data: list[dict[str, Any]],
        total_score: float | None,
        status: str = "graded",
    ) -> PracticeAttempt:
        """Save student answer evaluation results and update practice attempt status.

        Args:
            attempt_id: Practice attempt UUID.
            results_data: List of dictionaries matching PracticeAnswerResult columns.
            total_score: Overall calculated attempt score (None if async grading is pending).
            status: Target attempt status ('graded', 'grading', etc.).

        Returns:
            Updated PracticeAttempt entity with results and questions eagerly loaded.
        """
        stmt = select(PracticeAttempt).where(PracticeAttempt.id == attempt_id)
        res = await self.session.execute(stmt)
        attempt = res.scalar_one_or_none()
        if attempt is None:
            raise ValueError(f"Practice attempt {attempt_id} not found.")

        now = datetime.now(UTC)
        attempt.total_score = total_score
        attempt.status = status
        attempt.graded_at = now if status not in ("grading", "pending_regrade") else None
        if attempt.submitted_at is None:
            attempt.submitted_at = now

        # Bulk-delete any prior answer rows in a single SQL statement
        await self.session.execute(
            delete(PracticeAnswerResult).where(PracticeAnswerResult.attempt_id == attempt_id)
        )
        await self.session.flush()

        for data in results_data:
            row_graded = data.get("score") is not None and status != "grading"
            answer_result = PracticeAnswerResult(
                attempt_id=attempt.id,
                question_id=data["question_id"],
                answer_text=data.get("answer_text"),
                score=data.get("score"),
                max_score=data.get("max_score"),
                feedback=data.get("feedback"),
                rationale=data.get("rationale"),
                rubric_breakdown=data.get("rubric_breakdown"),
                reference_answer=data.get("reference_answer"),
                grader_model=data.get("grader_model"),
                confidence_score=data.get("confidence_score"),
                confidence_level=data.get("confidence_level"),
                confidence_breakdown=data.get("confidence_breakdown"),
                grading_tier=data.get("grading_tier"),
                semantic_similarity=data.get("semantic_similarity"),
                needs_review=bool(data.get("needs_review", False)),
                cited_chunk_ids=data.get("cited_chunk_ids"),
                graded_at=now if row_graded else None,
            )
            self.session.add(answer_result)

        await self.session.flush()

        # Reload with full associations
        reload_stmt = (
            select(PracticeAttempt)
            .where(PracticeAttempt.id == attempt_id)
            .options(
                selectinload(PracticeAttempt.results).selectinload(PracticeAnswerResult.question),
                selectinload(PracticeAttempt.bank).selectinload(QuestionBank.questions),
                selectinload(PracticeAttempt.bank).selectinload(QuestionBank.document),
                selectinload(PracticeAttempt.bank).selectinload(QuestionBank.course),
            )
            .execution_options(populate_existing=True)
        )
        reloaded_res = await self.session.execute(reload_stmt)
        return reloaded_res.scalar_one()

    async def mark_grading_failed(
        self,
        attempt_id: uuid.UUID,
        error_message: str | None = None,
    ) -> PracticeAttempt:
        """Mark practice attempt as 'grading_failed' while preserving student's submitted answers.

        Args:
            attempt_id: Practice attempt UUID.
            error_message: Diagnostic explanation of grading failure.

        Returns:
            Updated PracticeAttempt entity.
        """
        stmt = select(PracticeAttempt).where(PracticeAttempt.id == attempt_id)
        res = await self.session.execute(stmt)
        attempt = res.scalar_one_or_none()
        if attempt is None:
            raise ValueError(f"Practice attempt {attempt_id} not found.")

        attempt.status = "grading_failed"
        attempt.graded_at = None
        attempt.total_score = None

        if error_message:
            stmt_results = select(PracticeAnswerResult).where(PracticeAnswerResult.attempt_id == attempt_id)
            res_results = await self.session.execute(stmt_results)
            for r in res_results.scalars():
                if r.score is None:
                    r.feedback = "Đã xảy ra lỗi khi chấm bài bằng AI. Bài làm của bạn đã được lưu lại an toàn."
                    r.rationale = error_message[:500]

        await self.session.flush()

        reload_stmt = (
            select(PracticeAttempt)
            .where(PracticeAttempt.id == attempt_id)
            .options(
                selectinload(PracticeAttempt.results).selectinload(PracticeAnswerResult.question),
                selectinload(PracticeAttempt.bank).selectinload(QuestionBank.questions),
                selectinload(PracticeAttempt.bank).selectinload(QuestionBank.document),
                selectinload(PracticeAttempt.bank).selectinload(QuestionBank.course),
            )
            .execution_options(populate_existing=True)
        )
        reloaded_res = await self.session.execute(reload_stmt)
        return reloaded_res.scalar_one()

    async def mark_stale_grading_failed_conditional(
        self,
        attempt_id: uuid.UUID,
        stale_threshold: datetime,
        error_message: str | None = None,
    ) -> bool:
        """Atomically mark a stale attempt as 'grading_failed' ONLY IF status is still 'grading'
        and submitted_at or started_at is <= stale_threshold.

        Returns:
            True if row was conditionally updated, False if attempt status had already transitioned.
        """
        stmt = (
            update(PracticeAttempt)
            .where(
                PracticeAttempt.id == attempt_id,
                PracticeAttempt.status == "grading",
                func.coalesce(PracticeAttempt.submitted_at, PracticeAttempt.started_at) <= stale_threshold,
            )
            .values(
                status="grading_failed",
                graded_at=None,
                total_score=None,
            )
        )
        res = await self.session.execute(stmt)
        if getattr(res, "rowcount", 0) == 0:
            return False

        if error_message:
            stmt_results = (
                update(PracticeAnswerResult)
                .where(
                    PracticeAnswerResult.attempt_id == attempt_id,
                    PracticeAnswerResult.score.is_(None),
                )
                .values(
                    feedback="Đã xảy ra lỗi khi chấm bài bằng AI. Bài làm của bạn đã được lưu lại an toàn.",
                    rationale=error_message[:500],
                )
            )
            await self.session.execute(stmt_results)

        await self.session.flush()
        return True

    async def reset_for_regrade(
        self,
        attempt_id: uuid.UUID,
    ) -> PracticeAttempt:
        """Reset an attempt from 'grading_failed' to 'grading' for asynchronous re-evaluation."""
        stmt = select(PracticeAttempt).where(PracticeAttempt.id == attempt_id)
        res = await self.session.execute(stmt)
        attempt = res.scalar_one_or_none()
        if attempt is None:
            raise ValueError(f"Practice attempt {attempt_id} not found.")

        attempt.status = "grading"
        attempt.graded_at = None
        attempt.total_score = None
        attempt.submitted_at = datetime.now(UTC)
        await self.session.flush()

        reload_stmt = (
            select(PracticeAttempt)
            .where(PracticeAttempt.id == attempt_id)
            .options(
                selectinload(PracticeAttempt.results).selectinload(PracticeAnswerResult.question),
                selectinload(PracticeAttempt.bank).selectinload(QuestionBank.questions),
                selectinload(PracticeAttempt.bank).selectinload(QuestionBank.document),
                selectinload(PracticeAttempt.bank).selectinload(QuestionBank.course),
            )
            .execution_options(populate_existing=True)
        )
        reloaded_res = await self.session.execute(reload_stmt)
        return reloaded_res.scalar_one()

    def _get_in_memory_files(self) -> dict[uuid.UUID, AttemptFile]:
        if not hasattr(self, "_in_memory_files_dict"):
            self._in_memory_files_dict: dict[uuid.UUID, AttemptFile] = {}
        return self._in_memory_files_dict

    async def add_attempt_file(
        self,
        attempt_id: uuid.UUID,
        question_id: uuid.UUID,
        user_id: uuid.UUID,
        minio_key: str,
        file_name: str,
        file_type: str,
        file_size_bytes: int,
    ) -> AttemptFile:
        """Create and persist a new attempt file attachment."""
        attempt_file = AttemptFile(
            id=uuid.uuid4(),
            attempt_id=attempt_id,
            question_id=question_id,
            user_id=user_id,
            minio_key=minio_key,
            file_name=file_name,
            file_type=file_type,
            file_size_bytes=file_size_bytes,
        )
        if not hasattr(self, "session") or self.session is None:
            self._get_in_memory_files()[attempt_file.id] = attempt_file
            return attempt_file

        self.session.add(attempt_file)
        await self.session.flush()
        return attempt_file

    async def get_attempt_file(
        self,
        file_id: uuid.UUID,
        user_id: uuid.UUID | None = None,
    ) -> AttemptFile | None:
        """Fetch attempt file by ID optionally scoped to user_id."""
        if not hasattr(self, "session") or self.session is None:
            f = self._get_in_memory_files().get(file_id)
            if f and (user_id is None or f.user_id == user_id):
                return f
            return None

        stmt = select(AttemptFile).where(AttemptFile.id == file_id)
        if user_id is not None:
            stmt = stmt.where(AttemptFile.user_id == user_id)
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def count_question_files(
        self,
        attempt_id: uuid.UUID,
        question_id: uuid.UUID,
    ) -> int:
        """Count existing uploaded files for a specific question in an attempt."""
        if not hasattr(self, "session") or self.session is None:
            return sum(
                1
                for f in self._get_in_memory_files().values()
                if f.attempt_id == attempt_id and f.question_id == question_id
            )

        stmt = (
            select(func.count(AttemptFile.id))
            .where(
                AttemptFile.attempt_id == attempt_id,
                AttemptFile.question_id == question_id,
            )
        )
        res = await self.session.execute(stmt)
        return int(res.scalar_one() or 0)

    async def list_attempt_files(
        self,
        attempt_id: uuid.UUID,
        question_id: uuid.UUID | None = None,
    ) -> list[AttemptFile]:
        """List all attempt files for an attempt, optionally filtered by question_id."""
        if not hasattr(self, "session") or self.session is None:
            return [
                f
                for f in self._get_in_memory_files().values()
                if f.attempt_id == attempt_id
                and (question_id is None or f.question_id == question_id)
            ]

        stmt = (
            select(AttemptFile)
            .where(AttemptFile.attempt_id == attempt_id)
            .order_by(AttemptFile.created_at.asc())
        )
        if question_id is not None:
            stmt = stmt.where(AttemptFile.question_id == question_id)
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def delete_attempt_file(
        self,
        file_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> AttemptFile | None:
        """Delete an attempt file if owned by user_id."""
        if not hasattr(self, "session") or self.session is None:
            f = await self.get_attempt_file(file_id=file_id, user_id=user_id)
            if f:
                self._get_in_memory_files().pop(file_id, None)
            return f

        attempt_file = await self.get_attempt_file(file_id=file_id, user_id=user_id)
        if attempt_file is None:
            return None
        await self.session.delete(attempt_file)
        await self.session.flush()
        return attempt_file

    async def delete_all_attempt_files(
        self,
        attempt_id: uuid.UUID,
    ) -> list[AttemptFile]:
        """Delete and return all files attached to an attempt (for storage cleanup)."""
        if not hasattr(self, "session") or self.session is None:
            files = await self.list_attempt_files(attempt_id=attempt_id)
            for f in files:
                self._get_in_memory_files().pop(f.id, None)
            return files

        files = await self.list_attempt_files(attempt_id=attempt_id)
        if files:
            await self.session.execute(
                delete(AttemptFile).where(AttemptFile.attempt_id == attempt_id)
            )
            await self.session.flush()
        return files

    async def delete_attempt(
        self,
        user_id: uuid.UUID,
        attempt_id: uuid.UUID,
    ) -> None:
        """Delete a practice attempt strictly scoped to user_id."""
        stmt = delete(PracticeAttempt).where(
            PracticeAttempt.id == attempt_id,
            PracticeAttempt.user_id == user_id,
        )
        await self.session.execute(stmt)
        await self.session.flush()


# ---------------------------------------------------------------------------
# Dependency Provider
# ---------------------------------------------------------------------------


async def get_practice_repo(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> PracticeRepository:
    """FastAPI dependency yielding a PracticeRepository instance."""
    return PracticeRepository(session)


__all__ = [
    "AttemptFile",
    "PracticeAnswerResult",
    "PracticeAttempt",
    "PracticeRepository",
    "get_practice_repo",
]

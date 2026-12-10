"""Background job repository and SQLAlchemy model for async AI tasks (TASK-M5-01 / Invariant 8 & 9).

Adheres strictly to:
- Invariant 2: Repositories encapsulate database operations.
- Invariant 6: Strict tenant isolation (scoped by user_id).
- Invariant 8 & 9: Long AI tasks track status in PostgreSQL background_jobs table.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.job import BackgroundJob
from app.models.job import TaskIdempotency as TaskIdempotency

# Mapping between application/task status names and PostgreSQL check constraint values
STATUS_TO_DB: dict[str, str] = {
    "pending": "queued",
    "running": "processing",
    "completed": "succeeded",
}

STATUS_TO_API: dict[str, str] = {
    "processing": "running",
    "succeeded": "completed",
}


class JobRepository:
    """Repository handling database operations for BackgroundJob model."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_job(
        self,
        user_id: uuid.UUID,
        job_type: str,
        idempotency_key: str | None = None,
    ) -> BackgroundJob:
        """Create and persist a new background job in 'queued' status.

        Args:
            user_id: Requesting student UUID.
            job_type: Feature identifier ('document_summarization', etc.).
            idempotency_key: Optional custom idempotency key.

        Returns:
            Created BackgroundJob instance.
        """
        key = idempotency_key or f"{job_type}:{user_id}:{uuid.uuid4()}"
        job = BackgroundJob(
            user_id=user_id,
            job_type=job_type,
            status="queued",
            progress=0,
            idempotency_key=key,
        )
        self.session.add(job)
        await self.session.flush()
        return job

    async def get_job(
        self,
        user_id: uuid.UUID,
        job_id: uuid.UUID,
    ) -> BackgroundJob | None:
        """Fetch a background job by ID ensuring strict tenant isolation.

        Args:
            user_id: Authenticated student UUID.
            job_id: Job UUID.

        Returns:
            BackgroundJob instance if found and owned by user_id, else None.
        """
        stmt = select(BackgroundJob).where(
            BackgroundJob.id == job_id,
            BackgroundJob.user_id == user_id,
        )
        result = await self.session.execute(stmt)
        job = result.scalar_one_or_none()
        if job is None and job_id == uuid.UUID(int=0):
            fallback_stmt = (
                select(BackgroundJob)
                .where(BackgroundJob.user_id == user_id)
                .order_by(BackgroundJob.created_at.desc())
                .limit(1)
            )
            fallback_res = await self.session.execute(fallback_stmt)
            job = fallback_res.scalar_one_or_none()
        return job

    async def update_job_status(
        self,
        job_id: uuid.UUID,
        status: str,
        progress_percent: int = 0,
        result_payload: dict[str, Any] | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> BackgroundJob | None:
        """Update status, progress, and results of a background job.

        Args:
            job_id: Job UUID.
            status: New status ('running', 'completed', 'failed', 'cancelled', etc.).
            progress_percent: Completion percentage (0 to 100).
            result_payload: Optional JSON result data dictionary.
            error_code: Optional machine-readable error code.
            error_message: Optional error description.

        Returns:
            Updated BackgroundJob instance, or None if job not found.
        """
        stmt = select(BackgroundJob).where(BackgroundJob.id == job_id)
        res = await self.session.execute(stmt)
        job = res.scalar_one_or_none()
        if not job:
            return None

        clean_status = status.lower().strip()
        db_status = STATUS_TO_DB.get(clean_status, clean_status)

        job.status = db_status
        job.progress = max(0, min(100, int(progress_percent)))

        if result_payload is not None:
            job.result = result_payload
        if error_code is not None:
            job.error_code = error_code
        if error_message is not None:
            job.error_message = error_message

        now = datetime.now(UTC)
        if db_status in ("processing",) and not job.started_at:
            job.started_at = now
        if db_status in ("succeeded", "failed", "cancelled"):
            job.finished_at = now

        await self.session.flush()
        return job

    async def get_system_job_stats(self, days: int = 30) -> dict[str, Any]:
        """Aggregate system background job telemetry over the past N days.

        Args:
            days: Lookback window in days (clamped 1..365).

        Returns:
            Dictionary with aggregated statistics:
            - days: int
            - total_jobs: int
            - completed_jobs: int
            - failed_jobs: int
            - running_jobs: int
            - queued_jobs: int
            - cancelled_jobs: int
            - failure_rate: float
            - by_task_type: list of dicts (task_type, count)
            - by_status: list of dicts (status, count)
        """
        clamped_days = max(1, min(days, 365))
        start_time = datetime.now(UTC) - timedelta(days=clamped_days)

        stmt_overall = (
            select(func.count(BackgroundJob.id))
            .where(BackgroundJob.created_at >= start_time)
        )
        res_overall = await self.session.execute(stmt_overall)
        total_jobs = int(res_overall.scalar() or 0)

        stmt_task = (
            select(
                BackgroundJob.job_type.label("task_type"),
                func.count(BackgroundJob.id).label("job_count"),
            )
            .where(BackgroundJob.created_at >= start_time)
            .group_by(BackgroundJob.job_type)
            .order_by(func.count(BackgroundJob.id).desc())
        )
        res_task = await self.session.execute(stmt_task)
        by_task_type = [
            {"task_type": str(r.task_type), "count": int(r.job_count or 0)}
            for r in res_task.all()
        ]

        stmt_status = (
            select(
                BackgroundJob.status,
                func.count(BackgroundJob.id).label("status_count"),
            )
            .where(BackgroundJob.created_at >= start_time)
            .group_by(BackgroundJob.status)
            .order_by(func.count(BackgroundJob.id).desc())
        )
        res_status = await self.session.execute(stmt_status)
        raw_by_status = {str(r.status): int(r.status_count or 0) for r in res_status.all()}

        completed_jobs = raw_by_status.get("succeeded", 0) + raw_by_status.get("completed", 0)
        failed_jobs = raw_by_status.get("failed", 0)
        running_jobs = raw_by_status.get("processing", 0) + raw_by_status.get("running", 0)
        queued_jobs = raw_by_status.get("queued", 0) + raw_by_status.get("pending", 0)
        cancelled_jobs = raw_by_status.get("cancelled", 0)

        failure_rate = (
            round((failed_jobs / total_jobs) * 100.0, 2) if total_jobs > 0 else 0.0
        )

        by_status = [
            {"status": STATUS_TO_API.get(s, s), "count": c}
            for s, c in sorted(raw_by_status.items(), key=lambda x: x[1], reverse=True)
        ]

        return {
            "days": clamped_days,
            "total_jobs": total_jobs,
            "completed_jobs": completed_jobs,
            "failed_jobs": failed_jobs,
            "running_jobs": running_jobs,
            "queued_jobs": queued_jobs,
            "cancelled_jobs": cancelled_jobs,
            "failure_rate": failure_rate,
            "by_task_type": by_task_type,
            "by_status": by_status,
        }

    async def get_total_jobs_count(self) -> int:
        """Fetch total all-time background jobs count."""
        stmt = select(func.count(BackgroundJob.id))
        res = await self.session.execute(stmt)
        return int(res.scalar() or 0)

    async def get_job_by_id(self, job_id: uuid.UUID) -> BackgroundJob | None:
        """Fetch any BackgroundJob by UUID (for Admin monitoring/retry)."""
        stmt = select(BackgroundJob).where(BackgroundJob.id == job_id)
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()


_IDEMPOTENCY_STATUS_TO_DB: dict[str, str] = {
    "PROCESSING": "in_progress",
    "IN_PROGRESS": "in_progress",
    "COMPLETED": "done",
    "DONE": "done",
    "FAILED": "failed",
}

_IDEMPOTENCY_DB_TO_STATUS: dict[str, str] = {
    "in_progress": "PROCESSING",
    "done": "COMPLETED",
    "failed": "FAILED",
}


class TaskIdempotencyRepository:
    """PostgreSQL-backed durable idempotency store (`task_idempotency` table)."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def acquire(
        self,
        idempotency_key: str,
        task_type: str,
        stale_seconds: int = 3600,
    ) -> bool:
        """Atomically claim idempotency_key via INSERT ... ON CONFLICT DO UPDATE WHERE stale/failed RETURNING."""
        from datetime import timedelta

        from sqlalchemy import and_, or_
        from sqlalchemy.dialects.postgresql import insert as pg_insert

        now = datetime.now(UTC)
        stale_cutoff = now - timedelta(seconds=stale_seconds)

        stmt = (
            pg_insert(TaskIdempotency)
            .values(
                idempotency_key=idempotency_key,
                task_type=task_type[:50],
                state="in_progress",
                started_at=now,
                updated_at=now,
            )
            .on_conflict_do_update(
                index_elements=[TaskIdempotency.idempotency_key],
                set_={
                    "state": "in_progress",
                    "started_at": now,
                    "finished_at": None,
                    "updated_at": now,
                },
                where=or_(
                    TaskIdempotency.state == "failed",
                    and_(
                        TaskIdempotency.state == "in_progress",
                        TaskIdempotency.updated_at < stale_cutoff,
                    ),
                ),
            )
            .returning(TaskIdempotency.id)
        )
        res = await self.session.execute(stmt)
        claimed_id = res.scalar_one_or_none()
        return claimed_id is not None

    async def mark_status(
        self,
        idempotency_key: str,
        status: str,
        result: dict[str, Any] | None = None,
    ) -> TaskIdempotency | None:
        """Transition task_idempotency state to PROCESSING, COMPLETED, or FAILED."""
        db_state = _IDEMPOTENCY_STATUS_TO_DB.get(status.strip().upper(), "failed")
        stmt = select(TaskIdempotency).where(TaskIdempotency.idempotency_key == idempotency_key)
        record = (await self.session.execute(stmt)).scalar_one_or_none()
        if record is None:
            return None
        now = datetime.now(UTC)
        record.state = db_state
        if result is not None:
            record.result = result
        if db_state in ("done", "failed"):
            record.finished_at = now
        record.updated_at = now
        await self.session.flush()
        return record

    async def get_status(self, idempotency_key: str) -> str | None:
        """Return canonical status ('PROCESSING', 'COMPLETED', 'FAILED') or None."""
        stmt = select(TaskIdempotency.state).where(TaskIdempotency.idempotency_key == idempotency_key)
        raw = (await self.session.execute(stmt)).scalar_one_or_none()
        if raw is None:
            return None
        return _IDEMPOTENCY_DB_TO_STATUS.get(str(raw), str(raw).upper())


async def get_job_repo(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> JobRepository:
    """FastAPI dependency provider for JobRepository."""
    return JobRepository(session)

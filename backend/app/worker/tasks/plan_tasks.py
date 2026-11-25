"""Celery background worker tasks for asynchronous AI study plan generation.

Adheres strictly to EduSense Invariants:
- Invariant 4: Calls Gemini only through GeminiAdapter.
- Invariant 6: Strict tenant isolation (user_id scoping).
- Invariant 7: Atomic quota reservation and fail-closed manager.
- Invariant 8: Every worker task passes through the Idempotency Guard before execution.
- Invariant 9: Tasks pass IDs, not large payloads. Set max_retries with backoff.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import date
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.providers.gemini_adapter import get_gemini_adapter
from app.providers.usage_logger import AIUsageLogger
from app.repositories.ai_usage_repo import AIUsageRepository
from app.repositories.assignment_repo import AssignmentRepository
from app.repositories.chapter_repo import ChapterRepository
from app.repositories.course_repo import CourseRepository
from app.repositories.exam_repo import ExamRepository
from app.repositories.job_repo import JobRepository
from app.repositories.practice_repo import PracticeRepository
from app.repositories.schedule_repo import ScheduleRepository
from app.repositories.study_plan_repo import StudyPlanRepository
from app.repositories.summary_repo import SummaryRepository
from app.services.calendar_service import CalendarService
from app.services.quota_service import get_quota_service
from app.services.sanitizer import get_prompt_sanitizer
from app.services.study_plan_service import StudyPlanService
from app.worker.celery_app import celery_app
from app.worker.idempotency import idempotent_task

logger = logging.getLogger("edusense.worker.plan_tasks")

# Worker-dedicated async engine using NullPool to eliminate event-loop cross-contamination in prefork Celery
_worker_engine = create_async_engine(
    settings.database_url,
    poolclass=NullPool,
    echo=False,
)
worker_session_factory = async_sessionmaker(
    bind=_worker_engine,
    class_=AsyncSession,
    autoflush=False,
    expire_on_commit=False,
)


def _run_async(coro_fn: Any) -> Any:
    """Execute an async coroutine safely in Celery worker without closing shared event loops."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            raise RuntimeError("Event loop is closed")
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    return loop.run_until_complete(coro_fn())


@celery_app.task(
    name="app.worker.tasks.plan_tasks.generate_study_plan",
    bind=True,
    max_retries=2,
    default_retry_delay=30,
)
@idempotent_task(task_name="study_plan_generation", key_param="job_id")
def generate_study_plan_task(
    self: Any,
    job_id: str,
    user_id: str,
    name: str | None,
    start_date_str: str,
    end_date_str: str,
    target_goals: str | None = None,
    plan_code: str = "free",
) -> dict[str, Any]:
    """Execute asynchronous study plan generation in background Celery worker."""
    job_uuid = uuid.UUID(job_id)
    user_uuid = uuid.UUID(user_id)
    start_d = date.fromisoformat(start_date_str)
    end_d = date.fromisoformat(end_date_str)

    async def _execute() -> dict[str, Any]:
        async with worker_session_factory() as session:
            job_repo = JobRepository(session)
            study_plan_repo = StudyPlanRepository(session)
            course_repo = CourseRepository(session)
            assignment_repo = AssignmentRepository(session)
            exam_repo = ExamRepository(session)
            schedule_repo = ScheduleRepository(session)

            calendar_service = CalendarService(
                course_repo=course_repo,
                assignment_repo=assignment_repo,
                exam_repo=exam_repo,
                schedule_repo=schedule_repo,
                study_plan_repo=study_plan_repo,
            )

            gemini_adapter = get_gemini_adapter()
            sanitizer = get_prompt_sanitizer()
            quota_service = get_quota_service()
            usage_repo = AIUsageRepository(session)
            usage_logger = AIUsageLogger(repository=usage_repo)

            service = StudyPlanService(
                study_plan_repo=study_plan_repo,
                calendar_service=calendar_service,
                gemini_adapter=gemini_adapter,
                sanitizer=sanitizer,
                quota_service=quota_service,
                usage_logger=usage_logger,
                chapter_repo=ChapterRepository(session),
                practice_repo=PracticeRepository(session),
                summary_repo=SummaryRepository(session),
            )

            # Mark running
            await job_repo.update_job_status(
                job_id=job_uuid,
                status="running",
                progress_percent=25,
            )
            await session.commit()

            try:
                plan_dto = await service.generate_ai_study_plan(
                    user_id=user_uuid,
                    name=name,
                    start_date=start_d,
                    end_date=end_d,
                    target_goals=target_goals,
                    plan_code=plan_code,
                )
                await job_repo.update_job_status(
                    job_id=job_uuid,
                    status="completed",
                    progress_percent=100,
                    result_payload={
                        "plan_id": str(plan_dto.id),
                        "name": plan_dto.name,
                        "start_date": plan_dto.start_date.isoformat(),
                        "end_date": plan_dto.end_date.isoformat(),
                        "total_items": len(plan_dto.items or []),
                    },
                )
                await session.commit()
                return {
                    "job_id": job_id,
                    "status": "completed",
                    "plan_id": str(plan_dto.id),
                }
            except Exception as exc:
                logger.exception("Error executing generate_study_plan_task for job %s", job_id)
                await session.rollback()
                await job_repo.update_job_status(
                    job_id=job_uuid,
                    status="failed",
                    progress_percent=0,
                    error_message=str(exc),
                )
                await session.commit()
                raise

    return _run_async(_execute)

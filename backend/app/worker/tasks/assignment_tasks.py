"""Celery background worker task for asynchronous AI grading of assignment/project files."""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

from app.clients.storage_client import get_storage_client
from app.core.database import async_session_factory
from app.providers.gemini_adapter import (
    AllAIProvidersUnavailableError,
    GeminiCircuitOpenError,
    GeminiRateLimitError,
    GeminiTimeoutError,
    get_gemini_adapter,
)
from app.providers.usage_logger import AIUsageLogger
from app.repositories.ai_usage_repo import AIUsageRepository
from app.repositories.assignment_repo import AssignmentRepository
from app.repositories.course_repo import CourseRepository
from app.repositories.notification_repo import NotificationRepository
from app.services.assignment_service import AssignmentService
from app.services.quota_service import get_quota_service
from app.services.sanitizer import get_prompt_sanitizer
from app.worker.celery_app import celery_app
from app.worker.idempotency import idempotent_task

logger = logging.getLogger("edusense.worker.assignment")


def _run_async(coro_fn: Any) -> Any:
    """Execute async coroutine safely inside Celery worker."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            raise RuntimeError("Event loop is closed")
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(coro_fn())


def _build_review_idempotency_key(*args: Any, **kwargs: Any) -> str:
    assignment_id = kwargs.get("assignment_id_str") or (args[0] if args else "unknown")
    token = kwargs.get("review_token") or "default"
    return f"{assignment_id}:{token}"


@celery_app.task(
    name="app.worker.tasks.assignment.review_assignment_files",
    bind=True,
    max_retries=2,
    default_retry_delay=5,
)
@idempotent_task(task_name="assignment_ai_review", key_param=_build_review_idempotency_key)
def review_assignment_files_task(
    self: Any,
    assignment_id_str: str,
    user_id_str: str,
    plan_code: str = "free",
    review_token: str | None = None,
) -> dict[str, Any]:
    """Extract and review uploaded assignment/project files asynchronously."""
    del review_token
    assignment_uuid = uuid.UUID(assignment_id_str)
    user_uuid = uuid.UUID(user_id_str)

    async def _execute_review() -> dict[str, Any]:
        async with async_session_factory() as session:
            assignment_repo = AssignmentRepository(session)
            course_repo = CourseRepository(session)
            usage_repo = AIUsageRepository(session)
            notification_repo = NotificationRepository(session)

            service = AssignmentService(
                assignment_repo=assignment_repo,
                course_repo=course_repo,
                storage_client=get_storage_client(),
                quota_service=get_quota_service(),
                gemini_adapter=get_gemini_adapter(),
                usage_logger=AIUsageLogger(repository=usage_repo),
                sanitizer=get_prompt_sanitizer(),
                notification_repo=notification_repo,
            )

            try:
                dto = await service.process_background_ai_review(
                    user_id=user_uuid,
                    assignment_id=assignment_uuid,
                    plan_code=plan_code,
                )
                await session.commit()
                return {
                    "assignment_id": str(assignment_uuid),
                    "ai_review_status": dto.ai_review_status,
                    "ai_score": dto.ai_score,
                }
            except (
                AllAIProvidersUnavailableError,
                GeminiRateLimitError,
                GeminiTimeoutError,
                GeminiCircuitOpenError,
            ) as exc:
                logger.warning(
                    "Retryable AI error reviewing assignment %s: %s (retry %d/%d)",
                    assignment_uuid,
                    exc,
                    self.request.retries,
                    self.max_retries,
                )
                if self.request.retries < self.max_retries:
                    raise self.retry(exc=exc, countdown=5 * (2**self.request.retries)) from exc

                assignment = await assignment_repo.get_by_id_and_user(
                    assignment_id=assignment_uuid,
                    user_id=user_uuid,
                )
                if assignment is not None:
                    await assignment_repo.update_ai_review(
                        assignment,
                        ai_review_status="grading_failed",
                        ai_feedback="Hệ thống AI tạm thời quá tải khi chấm bài. Vui lòng thử lại sau.",
                    )
                    await session.commit()
                return {
                    "assignment_id": str(assignment_uuid),
                    "ai_review_status": "grading_failed",
                }

    return _run_async(_execute_review)

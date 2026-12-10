"""Celery background worker tasks for asynchronous practice essay grading.

Adheres strictly to EduSense Invariants:
- Invariant 2: Router -> Service -> Repository layering.
- Invariant 4: Calls Gemini only through GeminiAdapter.
- Invariant 6: Strict tenant isolation (all operations strictly scoped by user_id).
- Invariant 7: Atomic quota reservation and fail-closed manager before LLM calls.
- Invariant 8: Every worker task passes through the Idempotency Guard before execution.
- Invariant 9: Tasks pass IDs, not large payloads. Set max_retries with backoff.
- Invariant 11: Subjective and essay-answer grading is a REQUIRED core capability.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from app.core.database import create_worker_session_factory

async_session_factory = create_worker_session_factory()
from app.providers.embedding_adapter import get_embedding_adapter
from app.providers.gemini_adapter import (
    GeminiCircuitOpenError,
    GeminiRateLimitError,
    GeminiTimeoutError,
    get_gemini_adapter,
)
from app.providers.jev_adapter import get_jev_adapter
from app.providers.usage_logger import AIUsageLogger
from app.repositories.ai_usage_repo import AIUsageRepository
from app.repositories.chunk_repo import DocumentChunkRepository
from app.repositories.notification_repo import NotificationRepository
from app.repositories.practice_repo import PracticeRepository
from app.repositories.question_repo import QuestionRepository
from app.repositories.study_plan_repo import StudyPlanRepository
from app.repositories.weakness_repo import WeaknessRepository
from app.services.grading_service import GradingService
from app.services.quota_service import get_quota_service
from app.services.retrieval_service import RetrievalService
from app.services.sanitizer import get_prompt_sanitizer
from app.services.weakness_service import WeaknessService
from app.worker.async_runner import run_async
from app.worker.celery_app import TRANSIENT_TASK_EXCEPTIONS, celery_app
from app.worker.idempotency import idempotent_task

logger = logging.getLogger("edusense.worker.practice")


def _run_async(coro_fn: Any) -> Any:
    """Delegate to unified Celery worker event-loop runner (P3.2)."""
    return run_async(coro_fn)


@celery_app.task(
    name="app.worker.tasks.practice.grade_essay_attempt",
    bind=True,
    max_retries=2,
    default_retry_delay=5,
    autoretry_for=TRANSIENT_TASK_EXCEPTIONS,
    retry_backoff=True,
    retry_jitter=True,
    soft_time_limit=600,
    time_limit=660,
)
@idempotent_task(task_name="practice_essay_grading", key_param="attempt_id_str")
def grade_essay_attempt_task(
    self: Any,
    attempt_id_str: str,
    user_id_str: str,
    plan_code: str = "free",
    grading_token: str | None = None,
) -> dict[str, Any]:
    """Execute asynchronous essay grading for a practice attempt wrapped in Idempotency Guard.

    Args:
        self: Bound Celery task instance.
        attempt_id_str: UUID string of the PracticeAttempt.
        user_id_str: UUID string of the student owner.
        plan_code: Subscription tier ('free' or 'pro').

    Returns:
        Dictionary containing attempt_id, status, and total_score.
    """
    attempt_uuid = uuid.UUID(attempt_id_str)
    user_uuid = uuid.UUID(user_id_str)

    async def _execute_grading() -> dict[str, Any]:
        async with async_session_factory() as session:
            practice_repo = PracticeRepository(session)
            question_repo = QuestionRepository(session)
            usage_repo = AIUsageRepository(session)
            notification_repo = NotificationRepository(session)

            gemini_adapter = get_gemini_adapter()
            jev_adapter = get_jev_adapter()
            embedding_adapter = get_embedding_adapter()
            retrieval_service = RetrievalService(
                chunk_repo=DocumentChunkRepository(session),
                embedding_adapter=embedding_adapter,
            )
            from app.clients.redis_client import get_redis_client
            from app.services.token_budget_service import TokenBudgetService

            token_budget_service = TokenBudgetService(redis_client=get_redis_client())
            usage_logger = AIUsageLogger(
                repository=usage_repo,
                token_budget_service=token_budget_service,
            )
            quota_service = get_quota_service()
            sanitizer = get_prompt_sanitizer()
            weakness_service = WeaknessService(
                weakness_repo=WeaknessRepository(session),
                study_plan_repo=StudyPlanRepository(session),
            )

            grading_service = GradingService(
                practice_repo=practice_repo,
                question_repo=question_repo,
                gemini_adapter=gemini_adapter,
                quota_service=quota_service,
                usage_logger=usage_logger,
                sanitizer=sanitizer,
                notification_repo=notification_repo,
                jev_adapter=jev_adapter,
                retrieval_service=retrieval_service,
                embedding_adapter=embedding_adapter,
                weakness_service=weakness_service,
                token_budget_service=token_budget_service,
            )

            try:
                result = await grading_service.process_background_grading(
                    user_id=user_uuid,
                    attempt_id=attempt_uuid,
                    plan_code=plan_code,
                    grading_token=grading_token,
                )
                await session.commit()
                return {
                    "attempt_id": str(attempt_uuid),
                    "status": result.status,
                    "total_score": result.total_score,
                }
            except (GeminiRateLimitError, GeminiTimeoutError, GeminiCircuitOpenError) as retryable_exc:
                logger.warning(
                    "Retryable AI error grading attempt %s: %s (retry %d/%d)",
                    attempt_uuid,
                    retryable_exc,
                    self.request.retries,
                    self.max_retries,
                )
                await session.rollback()
                if self.request.retries < self.max_retries:
                    countdown = 5 * (2 ** self.request.retries)
                    raise self.retry(exc=retryable_exc, countdown=countdown)
                # Max retries exhausted
                logger.error("Max retries exhausted grading attempt %s, marking grading_failed", attempt_uuid)
                async with async_session_factory() as err_session:
                    err_repo = PracticeRepository(err_session)
                    err_notif_repo = NotificationRepository(err_session)
                    await err_repo.mark_grading_failed(attempt_uuid, str(retryable_exc))
                    err_service = GradingService(
                        practice_repo=err_repo,
                        question_repo=QuestionRepository(err_session),
                        gemini_adapter=gemini_adapter,
                        quota_service=quota_service,
                        usage_logger=usage_logger,
                        sanitizer=sanitizer,
                        notification_repo=err_notif_repo,
                    )
                    await err_service._send_failed_notification(user_uuid, attempt_uuid, "Bài luyện tập")
                    await err_session.commit()
                from app.worker.idempotency import get_idempotency_guard
                get_idempotency_guard().release(key=attempt_id_str, task_name="practice_essay_grading")
                return {
                    "attempt_id": str(attempt_uuid),
                    "status": "grading_failed",
                    "error": str(retryable_exc),
                }
            except Exception as fatal_exc:
                logger.exception("Fatal error grading attempt %s", attempt_uuid)
                await session.rollback()
                async with async_session_factory() as err_session:
                    err_repo = PracticeRepository(err_session)
                    err_notif_repo = NotificationRepository(err_session)
                    await err_repo.mark_grading_failed(attempt_uuid, str(fatal_exc))
                    err_service = GradingService(
                        practice_repo=err_repo,
                        question_repo=QuestionRepository(err_session),
                        gemini_adapter=gemini_adapter,
                        quota_service=quota_service,
                        usage_logger=usage_logger,
                        sanitizer=sanitizer,
                        notification_repo=err_notif_repo,
                    )
                    await err_service._send_failed_notification(user_uuid, attempt_uuid, "Bài luyện tập")
                    await err_session.commit()
                from app.worker.idempotency import get_idempotency_guard
                get_idempotency_guard().release(key=attempt_id_str, task_name="practice_essay_grading")
                return {
                    "attempt_id": str(attempt_uuid),
                    "status": "grading_failed",
                    "error": str(fatal_exc),
                }

    return _run_async(_execute_grading)

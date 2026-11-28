"""Celery background worker tasks for asynchronous document summarization.

Adheres strictly to EduSense Invariants:
- Invariant 4: Calls Gemini only through GeminiAdapter.
- Invariant 6: Strict tenant isolation (user_id and document_id scoping).
- Invariant 7: Atomic quota reservation and fail-closed manager.
- Invariant 8: Every worker task passes through the Idempotency Guard before execution.
- Invariant 9: Tasks pass IDs, not large payloads. Set max_retries with backoff.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

from app.core.database import async_session_factory
from app.providers.gemini_adapter import (
    AllAIProvidersUnavailableError,
    GeminiCircuitOpenError,
    GeminiRateLimitError,
    GeminiServiceUnavailableError,
    GeminiTimeoutError,
    get_gemini_adapter,
)
from app.providers.usage_logger import AIUsageLogger
from app.repositories.ai_usage_repo import AIUsageRepository
from app.repositories.chapter_repo import ChapterRepository
from app.repositories.chunk_repo import DocumentChunkRepository
from app.repositories.clo_repo import CLORepository
from app.repositories.document_repo import DocumentRepository
from app.repositories.job_repo import JobRepository
from app.repositories.summary_repo import SummaryRepository
from app.services.quota_service import get_quota_service
from app.services.sanitizer import get_prompt_sanitizer
from app.services.summary_service import SummaryService
from app.worker.celery_app import celery_app
from app.worker.idempotency import idempotent_task

logger = logging.getLogger("edusense.worker.summaries")


@celery_app.task(
    name="app.worker.tasks.summary.generate_summary",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
@idempotent_task(task_name="document_summarization", key_param="job_id")
def generate_summary_task(
    self: Any,
    job_id: str,
    document_id: str,
    user_id: str,
    summary_scope_mode: str = "chapter_current",
    plan_code: str = "free",
    chapter_id: str | None = None,
    chapter_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Execute asynchronous progress-scoped summarization pipeline wrapped in Idempotency Guard."""
    job_uuid = uuid.UUID(job_id)
    doc_uuid = uuid.UUID(document_id)
    user_uuid = uuid.UUID(user_id)
    chapter_uuid = uuid.UUID(chapter_id) if chapter_id else None
    chapter_uuids = [uuid.UUID(cid) for cid in chapter_ids] if chapter_ids else None

    async def _execute_summary() -> dict[str, Any]:
        async with async_session_factory() as session:
            job_repo = JobRepository(session)
            summary_repo = SummaryRepository(session)
            doc_repo = DocumentRepository(session)
            chunk_repo = DocumentChunkRepository(session)
            chapter_repo = ChapterRepository(session)
            clo_repo = CLORepository(session)
            usage_repo = AIUsageRepository(session)

            gemini_adapter = get_gemini_adapter()
            usage_logger = AIUsageLogger(repository=usage_repo)
            quota_service = get_quota_service()
            sanitizer = get_prompt_sanitizer()

            service = SummaryService(
                summary_repo=summary_repo,
                document_repo=doc_repo,
                chunk_repo=chunk_repo,
                job_repo=job_repo,
                gemini_adapter=gemini_adapter,
                usage_logger=usage_logger,
                quota_service=quota_service,
                sanitizer=sanitizer,
                chapter_repo=chapter_repo,
                clo_repo=clo_repo,
            )

            await job_repo.update_job_status(
                job_id=job_uuid,
                status="running",
                progress_percent=20,
            )
            await session.commit()

            try:
                summary_dto = await service.generate_summary(
                    user_id=user_uuid,
                    document_id=doc_uuid,
                    summary_scope_mode=summary_scope_mode,
                    chapter_id=chapter_uuid,
                    chapter_ids=chapter_uuids,
                    plan_code=plan_code,
                )

                await job_repo.update_job_status(
                    job_id=job_uuid,
                    status="completed",
                    progress_percent=100,
                    result_payload={"summary_id": str(summary_dto.id)},
                )
                await session.commit()
                return {
                    "job_id": job_id,
                    "status": "completed",
                    "summary_id": str(summary_dto.id),
                }
            except (
                AllAIProvidersUnavailableError,
                GeminiRateLimitError,
                GeminiTimeoutError,
                GeminiCircuitOpenError,
                GeminiServiceUnavailableError,
            ) as retryable_exc:
                retries = int(getattr(getattr(self, "request", None), "retries", 0) or 0)
                max_retries = int(getattr(self, "max_retries", 0) or 0)
                if retries < max_retries and hasattr(self, "retry"):
                    countdown = 30 * (2**retries)
                    logger.warning(
                        "Retryable AI outage in summary job %s (%s); queuing auto-retry %d/%d in %ds",
                        job_id,
                        type(retryable_exc).__name__,
                        retries + 1,
                        max_retries,
                        countdown,
                    )
                    await job_repo.update_job_status(
                        job_id=job_uuid,
                        status="pending",
                        progress_percent=10,
                        error_code=type(retryable_exc).__name__,
                        error_message=(
                            "Hệ thống AI đang tạm gián đoạn. Tác vụ đã được giữ trong hàng đợi "
                            "và sẽ tự động thử lại."
                        ),
                    )
                    await session.commit()
                    raise self.retry(exc=retryable_exc, countdown=countdown)
                error_code = type(retryable_exc).__name__
                error_message = (
                    "Hệ thống AI đang tạm gián đoạn sau nhiều lần thử lại. "
                    "Vui lòng nhấn Thử lại sau ít phút."
                )
                logger.exception("Summary generation task exhausted retries for job %s", job_id)
                await job_repo.update_job_status(
                    job_id=job_uuid,
                    status="failed",
                    progress_percent=0,
                    error_code=error_code,
                    error_message=error_message,
                )
                await session.commit()
                raise
            except Exception as exc:
                error_code = type(exc).__name__
                error_message = str(exc)
                logger.exception("Summary generation task failed for job %s", job_id)
                await job_repo.update_job_status(
                    job_id=job_uuid,
                    status="failed",
                    progress_percent=0,
                    error_code=error_code,
                    error_message=error_message,
                )
                await session.commit()
                raise

    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            raise RuntimeError("Event loop is closed")
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    return loop.run_until_complete(_execute_summary())

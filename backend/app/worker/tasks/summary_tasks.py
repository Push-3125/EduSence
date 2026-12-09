"""Celery background worker tasks for asynchronous resumable Map-Reduce document summarization.

Adheres strictly to EduSense Invariants & YC 2 (Audit #1, #2):
- Invariant 4: Calls LLM only through GeminiAdapter (with failover).
- Invariant 6: Strict tenant isolation (user_id and document_id scoping).
- Invariant 7: Atomic quota & fail-closed token budget checks.
- Audit #1: Uses BatchSummaryService + BatchCheckpointRepository committing after each batch.
- Audit #2: Uses valid DB status 'queued' on retry (never CheckViolationError 'pending').
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

from app.clients.redis_client import get_redis_client
from app.core.database import create_worker_session_factory

async_session_factory = create_worker_session_factory()
from app.providers.embedding_adapter import get_embedding_adapter
from app.providers.gemini_adapter import (
    GeminiCircuitOpenError,
    GeminiRateLimitError,
    GeminiTimeoutError,
    get_gemini_adapter,
)
from app.providers.usage_logger import AIUsageLogger
from app.repositories.ai_usage_repo import AIUsageRepository
from app.repositories.batch_checkpoint_repo import BatchCheckpointRepository
from app.repositories.chapter_repo import ChapterRepository
from app.repositories.chunk_repo import DocumentChunkRepository
from app.repositories.clo_repo import CLORepository
from app.repositories.document_repo import DocumentRepository
from app.repositories.job_repo import JobRepository
from app.repositories.summary_repo import SummaryRepository
from app.services.batch_summary_service import BatchSummaryService
from app.services.quota_service import get_quota_service
from app.services.sanitizer import get_prompt_sanitizer
from app.services.summary_service import SummaryService
from app.services.token_budget_service import TokenBudgetService
from app.worker.celery_app import celery_app
from app.worker.idempotency import idempotent_task

logger = logging.getLogger("edusense.worker.summaries")

_RETRYABLE_AI_ERRORS = (
    GeminiRateLimitError,
    GeminiTimeoutError,
    GeminiCircuitOpenError,
    TimeoutError,
    ConnectionError,
)


@celery_app.task(
    name="app.worker.tasks.summary.generate_summary",
    bind=True,
    max_retries=3,
    default_retry_delay=30,
)
@idempotent_task(task_name="document_summarization", key_param="job_id")
def generate_summary_task(
    self: Any,
    job_id: str,
    document_id: str,
    user_id: str,
    summary_type: str = "general",
    plan_code: str = "free",
    summary_scope_mode: str = "document_outline",
    chapter_id: str | None = None,
    chapter_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Execute async resumable Map-Reduce summarization wrapped in Idempotency Guard."""
    job_uuid = uuid.UUID(job_id)
    doc_uuid = uuid.UUID(document_id)
    user_uuid = uuid.UUID(user_id)
    parsed_chapter_id = uuid.UUID(chapter_id) if chapter_id else None
    parsed_chapter_ids = [uuid.UUID(c) for c in (chapter_ids or [])]

    async def _execute_summary() -> dict[str, Any]:
        async with async_session_factory() as session:
            job_repo = JobRepository(session)
            summary_repo = SummaryRepository(session)
            doc_repo = DocumentRepository(session)
            chunk_repo = DocumentChunkRepository(session)
            usage_repo = AIUsageRepository(session)
            checkpoint_repo = BatchCheckpointRepository(session)
            chapter_repo = ChapterRepository(session)
            clo_repo = CLORepository(session)

            gemini_adapter = get_gemini_adapter()
            embedding_adapter = get_embedding_adapter()
            redis_client = get_redis_client()
            token_budget_service = TokenBudgetService(redis_client=redis_client)
            usage_logger = AIUsageLogger(
                repository=usage_repo,
                token_budget_service=token_budget_service,
            )
            quota_service = get_quota_service()
            sanitizer = get_prompt_sanitizer()

            batch_service = BatchSummaryService(
                checkpoint_repo=checkpoint_repo,
                gemini_adapter=gemini_adapter,
                embedding_adapter=embedding_adapter,
                token_budget_service=token_budget_service,
                usage_logger=usage_logger,
                sanitizer=sanitizer,
            )

            service = SummaryService(
                summary_repo=summary_repo,
                document_repo=doc_repo,
                chunk_repo=chunk_repo,
                job_repo=job_repo,
                gemini_adapter=gemini_adapter,
                usage_logger=usage_logger,
                quota_service=quota_service,
                sanitizer=sanitizer,
                embedding_adapter=embedding_adapter,
                token_budget_service=token_budget_service,
                batch_summary_service=batch_service,
                chapter_repo=chapter_repo,
                clo_repo=clo_repo,
            )

            await job_repo.update_job_status(
                job_id=job_uuid,
                status="running",
                progress_percent=10,
                result_payload={
                    "completed_batches": 0,
                    "total_batches": 0,
                    "current_stage": "preparing",
                },
            )
            await session.commit()

            async def _report_progress(
                completed_batches: int,
                total_batches: int,
                stage: str,
                pct: int,
            ) -> None:
                await job_repo.update_job_status(
                    job_id=job_uuid,
                    status="running",
                    progress_percent=max(10, min(95, pct)),
                    result_payload={
                        "completed_batches": completed_batches,
                        "total_batches": total_batches,
                        "current_stage": stage,
                    },
                )
                await session.commit()

            try:
                summary_dto = await service.generate_summary(
                    user_id=user_uuid,
                    document_id=doc_uuid,
                    summary_type=summary_type,
                    plan_code=plan_code,
                    summary_scope_mode=summary_scope_mode,
                    chapter_id=parsed_chapter_id,
                    chapter_ids=parsed_chapter_ids or None,
                    job_id=job_uuid,
                    on_batch_progress=_report_progress,
                )

                await job_repo.update_job_status(
                    job_id=job_uuid,
                    status="completed",
                    progress_percent=100,
                    result_payload={
                        "summary_id": str(summary_dto.id),
                        "completed_batches": summary_dto.total_batches or 1,
                        "total_batches": summary_dto.total_batches or 1,
                        "current_stage": "completed",
                    },
                )
                await session.commit()
                return {
                    "job_id": job_id,
                    "status": "completed",
                    "summary_id": str(summary_dto.id),
                }
            except _RETRYABLE_AI_ERRORS as exc:
                retries = getattr(self.request, "retries", 0)
                max_retries = getattr(self, "max_retries", 3)
                if retries < max_retries:
                    logger.warning(
                        "Retryable AI error on summary job %s (attempt %d/%d): %s",
                        job_id,
                        retries + 1,
                        max_retries,
                        exc,
                    )
                    # Audit #2: use valid DB status 'queued' (never 'pending')
                    await job_repo.update_job_status(
                        job_id=job_uuid,
                        status="queued",
                        error_code=type(exc).__name__,
                        error_message=str(exc)[:500],
                    )
                    await session.commit()
                    raise self.retry(exc=exc, countdown=30 * (retries + 1))

                await job_repo.update_job_status(
                    job_id=job_uuid,
                    status="failed",
                    error_code=type(exc).__name__,
                    error_message=str(exc)[:500],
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
                    error_message=error_message[:500],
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

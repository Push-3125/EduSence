"""Centralized Celery Task Queue Client (Figure 7 / §4.3.2.2).

Encapsulates all Celery broker dispatches so business services never call
`.delay()` directly across layers and automatically propagates X-Correlation-ID
in Celery task headers for end-to-end distributed tracing.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from app.core.logging import CORRELATION_ID_HEADER, get_correlation_id

logger = logging.getLogger("edusense.clients.queue")


class TaskQueueClient:
    """Client adapter for dispatching background tasks to Celery queues."""

    def _headers(self, extra: dict[str, Any] | None = None) -> dict[str, Any]:
        headers: dict[str, Any] = {}
        cid = get_correlation_id()
        if cid:
            headers[CORRELATION_ID_HEADER] = cid
        if extra:
            headers.update(extra)
        return headers

    def dispatch_task(
        self,
        task_name: str,
        *,
        args: list[Any] | tuple[Any, ...] | None = None,
        kwargs: dict[str, Any] | None = None,
        queue: str | None = None,
        countdown: int | None = None,
    ) -> str:
        """Dispatch any registered Celery task by name with correlation headers."""
        send_kwargs: dict[str, Any] = {
            "args": list(args or ()),
            "kwargs": dict(kwargs or {}),
            "headers": self._headers(),
        }
        if queue:
            send_kwargs["queue"] = queue
        if countdown is not None:
            send_kwargs["countdown"] = countdown

        from app.worker.celery_app import celery_app

        async_result = celery_app.send_task(task_name, **send_kwargs)
        task_id = str(getattr(async_result, "id", ""))
        logger.info(
            "Dispatched Celery task %s to queue=%s task_id=%s",
            task_name,
            queue or "default",
            task_id,
        )
        return task_id

    async def adispatch_task(
        self,
        task_name: str,
        *,
        args: list[Any] | tuple[Any, ...] | None = None,
        kwargs: dict[str, Any] | None = None,
        queue: str | None = None,
        countdown: int | None = None,
    ) -> str:
        """Non-blocking async wrapper offloading celery_app.send_task to a thread (P3.11 [L2])."""
        return await asyncio.to_thread(
            self.dispatch_task,
            task_name,
            args=args,
            kwargs=kwargs,
            queue=queue,
            countdown=countdown,
        )

    def enqueue_document_ingestion(
        self,
        document_id: str,
        user_id: str,
        **kwargs: Any,
    ) -> str:
        """Enqueue C4 Level 4 document ingestion & vector embedding pipeline."""
        return self.dispatch_task(
            "app.worker.tasks.document.ingest_document",
            kwargs={"document_id": str(document_id), "user_id": str(user_id), **kwargs},
            queue="documents",
        )

    def enqueue_document_summarization(
        self,
        job_id: str,
        user_id: str,
        document_id: str,
        plan_code: str = "free",
        style: str = "detailed",
    ) -> str:
        """Enqueue asynchronous document summarization job."""
        return self.dispatch_task(
            "app.worker.tasks.summary.generate_summary",
            kwargs={
                "job_id": str(job_id),
                "document_id": str(document_id),
                "user_id": str(user_id),
                "summary_type": style,
                "plan_code": plan_code,
            },
            queue="summaries",
        )

    def enqueue_question_bank_generation(
        self,
        job_id: str,
        user_id: str,
        payload: dict[str, Any],
    ) -> str:
        """Enqueue asynchronous question bank generation job."""
        return self.dispatch_task(
            "app.worker.tasks.question_tasks.generate_question_bank_task",
            kwargs={
                "job_id": str(job_id),
                "user_id": str(user_id),
                "payload": payload,
            },
            queue="default",
        )

    def enqueue_practice_grading(
        self,
        attempt_id: str,
        user_id: str,
        plan_code: str = "free",
        queue: str = "default",
        grading_token: str | None = None,
    ) -> str:
        """Enqueue asynchronous practice attempt grading job."""
        task_kwargs: dict[str, Any] = {
            "attempt_id_str": str(attempt_id),
            "user_id_str": str(user_id),
            "plan_code": plan_code,
        }
        if grading_token is not None:
            task_kwargs["grading_token"] = grading_token
        return self.dispatch_task(
            "app.worker.tasks.practice.grade_essay_attempt",
            kwargs=task_kwargs,
            queue=queue,
        )

    def enqueue_study_plan_generation(
        self,
        job_id: str,
        user_id: str,
        payload: dict[str, Any],
    ) -> str:
        """Enqueue asynchronous AI study plan generation job."""
        return self.dispatch_task(
            "app.worker.tasks.plan_tasks.generate_study_plan",
            kwargs={
                "job_id": str(job_id),
                "user_id": str(user_id),
                **payload,
            },
            queue="default",
        )

    def enqueue_email(
        self,
        to_email: str,
        subject: str,
        body_text: str,
        *,
        body_html: str | None = None,
        user_id: str | None = None,
        notification_type: str | None = None,
        category: str | None = None,
        deduplication_key: str | None = None,
    ) -> str:
        """Enqueue outbound SMTP email delivery onto the dedicated `emails` Celery queue."""
        return self.dispatch_task(
            "app.worker.tasks.email_tasks.send_email_task",
            kwargs={
                "to_email": to_email,
                "subject": subject,
                "body_text": body_text,
                "body_html": body_html,
                "user_id": str(user_id) if user_id else None,
                "notification_type": notification_type,
                "category": category,
                "deduplication_key": deduplication_key,
            },
            queue="emails",
        )

    def enqueue_reembed_missing_vectors(self, batch_size: int = 64) -> str:
        """Enqueue re-embedding task for NULL pgvector rows."""
        return self.dispatch_task(
            "app.worker.tasks.document_tasks.reembed_missing_vectors_task",
            kwargs={"batch_size": batch_size},
            queue="documents",
        )


_default_queue_client: TaskQueueClient | None = None


def get_queue_client() -> TaskQueueClient:
    """FastAPI dependency returning TaskQueueClient singleton."""
    global _default_queue_client
    if _default_queue_client is None:
        _default_queue_client = TaskQueueClient()
    return _default_queue_client


__all__ = [
    "TaskQueueClient",
    "get_queue_client",
]

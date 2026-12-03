"""Celery background tasks for isolated 1-1 course NotebookLM sync (Task 4.2)."""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any, Literal

from app.core.database import create_worker_session_factory

async_session_factory = create_worker_session_factory()
from app.providers.notebooklm_provider import get_notebooklm_provider
from app.providers.usage_logger import sanitize_error_message
from app.repositories.chunk_repo import DocumentChunkRepository
from app.repositories.course_repo import CourseRepository
from app.repositories.document_repo import DocumentRepository
from app.repositories.notebook_mapping_repo import NotebookMappingRepository
from app.services.notebook_sync_service import NotebookSyncService
from app.worker.celery_app import celery_app
from app.worker.idempotency import idempotent_task

logger = logging.getLogger("edusense.worker.notebook")


def _notebook_sync_key(*args: Any, **kwargs: Any) -> str:
    """Build deterministic idempotency key from task arguments."""
    course_id = kwargs.get("course_id")
    if course_id is None:
        course_id = args[1] if len(args) > 1 else (args[0] if args else "unknown")

    document_id = kwargs.get("document_id")
    if document_id is None and len(args) > 2:
        document_id = args[2]

    action = kwargs.get("action")
    if action is None:
        action = args[3] if len(args) > 3 else "upsert"

    suffix = kwargs.get("idempotency_suffix")
    base = f"{course_id}:{document_id or 'all'}:{action}"
    return f"{base}:{suffix}" if suffix else base


@celery_app.task(
    name="app.worker.tasks.notebook.sync_course_document",
    bind=True,
    max_retries=3,
    default_retry_delay=30,
)
@idempotent_task(task_name="notebook_sync", key_param=_notebook_sync_key)
def sync_course_document_to_notebooklm_task(
    self: Any,
    course_id: str,
    document_id: str | None = None,
    action: Literal["upsert", "delete"] = "upsert",
    user_id: str | None = None,
    idempotency_suffix: str | None = None,
    notebook_source_id: str | None = None,
) -> dict[str, Any]:
    """Synchronize a document (or entire course) to its isolated NotebookLM notebook."""
    del self, idempotency_suffix  # unused at runtime; used by Celery bind & idempotency key

    course_uuid = uuid.UUID(str(course_id))
    doc_uuid = uuid.UUID(str(document_id)) if document_id else None
    user_uuid = uuid.UUID(str(user_id)) if user_id else None

    async def _execute_sync() -> dict[str, Any]:
        async with async_session_factory() as session:
            course_repo = CourseRepository(session)
            doc_repo = DocumentRepository(session)
            chunk_repo = DocumentChunkRepository(session)
            mapping_repo = NotebookMappingRepository(session)

            resolved_user_uuid = user_uuid
            if resolved_user_uuid is None:
                from app.repositories.course_repo import Course

                course_obj = await session.get(Course, course_uuid)
                if course_obj is None:
                    raise ValueError(f"Course '{course_uuid}' not found.")
                resolved_user_uuid = course_obj.user_id

            sync_service = NotebookSyncService(
                course_repo=course_repo,
                document_repo=doc_repo,
                chunk_repo=chunk_repo,
                mapping_repo=mapping_repo,
                notebooklm_provider=get_notebooklm_provider(),
            )
            try:
                if doc_uuid is not None:
                    result = await sync_service.sync_course_document(
                        course_id=course_uuid,
                        document_id=doc_uuid,
                        user_id=resolved_user_uuid,
                        action=action,
                        notebook_source_id=notebook_source_id,
                    )
                else:
                    result = await sync_service.sync_course(
                        course_id=course_uuid,
                        user_id=resolved_user_uuid,
                    )
                await session.commit()
                return result
            except Exception:
                await session.commit()
                raise

    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            raise RuntimeError("Event loop is closed")
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    try:
        return loop.run_until_complete(_execute_sync())
    except Exception as exc:
        logger.error(
            "NotebookLM sync task failed for course_id=%s document_id=%s action=%s: %s",
            course_id,
            document_id,
            action,
            sanitize_error_message(str(exc)),
        )
        raise


def enqueue_notebooklm_sync(
    *,
    course_id: str | uuid.UUID,
    document_id: str | uuid.UUID | None = None,
    action: Literal["upsert", "delete"] = "upsert",
    user_id: str | uuid.UUID | None = None,
    high_priority: bool = False,
    idempotency_suffix: str | None = None,
    notebook_source_id: str | None = None,
) -> bool:
    """Enqueue NotebookLM background sync task with optional priority=9 escalation."""
    task_kwargs: dict[str, Any] = {
        "course_id": str(course_id),
        "document_id": str(document_id) if document_id is not None else None,
        "action": action,
        "user_id": str(user_id) if user_id is not None else None,
        "idempotency_suffix": idempotency_suffix,
        "notebook_source_id": notebook_source_id,
    }
    try:
        sync_course_document_to_notebooklm_task.apply_async(
            kwargs=task_kwargs,
            priority=9 if high_priority else 5,
        )
        return True
    except Exception as exc:
        logger.warning(
            "Failed to enqueue NotebookLM sync task for course_id=%s (%s).",
            course_id,
            sanitize_error_message(str(exc)),
        )
        return False


__all__ = [
    "enqueue_notebooklm_sync",
    "sync_course_document_to_notebooklm_task",
]

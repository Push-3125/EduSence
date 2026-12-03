"""Celery background worker tasks for document text extraction, chunking, and pgvector embedding.

Adheres strictly to EduSense Invariants:
- Invariant 4: Embeddings called exclusively through shared EmbeddingAdapter provider.
- Invariant 6: Strict tenant isolation (retrieval/processing strictly scoped by user_id).
- Invariant 8: Every worker task passes through the Idempotency Guard before execution.
- Invariant 9: Tasks pass IDs, not large payloads. Set max_retries with backoff.
"""

import asyncio
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from app.clients.storage_client import get_storage_client
from app.core.config import settings
from app.core.database import create_worker_session_factory
from app.providers.embedding_adapter import get_embedding_adapter
from app.providers.gemini_adapter import get_gemini_adapter
from app.providers.usage_logger import AIUsageLogger
from app.repositories.ai_usage_repo import AIUsageRepository
from app.repositories.chapter_repo import ChapterRepository
from app.repositories.chunk_repo import DocumentChunkRepository
from app.repositories.course_repo import CourseRepository
from app.repositories.course_summary_repo import CourseSummaryRepository
from app.repositories.document_repo import DocumentRepository
from app.services.chapter_service import ChapterService
from app.services.chunking_service import get_chunking_service
from app.services.document_service import DocumentService
from app.services.extraction_service import get_extraction_service
from app.services.sanitizer import get_prompt_sanitizer
from app.worker.celery_app import celery_app
from app.worker.idempotency import idempotent_task
from app.worker.tasks.notebook_tasks import enqueue_notebooklm_sync

logger = logging.getLogger("edusense.worker.documents")

async_session_factory = create_worker_session_factory()


@celery_app.task(
    name="app.worker.tasks.document.ingest_document",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
@idempotent_task(task_name="document_ingestion", key_param="document_id")
def ingest_document_task(
    self: Any, document_id: str, user_id: str | None = None
) -> dict[str, str]:
    """Execute asynchronous document ingestion pipeline wrapped in Idempotency Guard.

    Args:
        document_id: UUID string of the document to ingest.
        user_id: Optional UUID string of the student owner (resolved from DB if omitted).

    Returns:
        Dict with status and document_id.
    """
    doc_uuid = uuid.UUID(document_id)
    user_uuid = uuid.UUID(user_id) if user_id else None

    async def _execute_ingestion() -> str:
        async with async_session_factory() as session:
            doc_repo = DocumentRepository(session)
            course_repo = CourseRepository(session)
            chunk_repo = DocumentChunkRepository(session)
            storage_client = get_storage_client()
            embedding_adapter = get_embedding_adapter()
            extraction_svc = get_extraction_service()
            chunking_svc = get_chunking_service()

            resolved_user_uuid = user_uuid
            if resolved_user_uuid is None:
                from app.repositories.document_repo import Document

                doc_obj = await session.get(Document, doc_uuid)
                if doc_obj is None:
                    raise ValueError(f"Document '{doc_uuid}' not found.")
                resolved_user_uuid = doc_obj.user_id

            service = DocumentService(
                document_repo=doc_repo,
                course_repo=course_repo,
                storage_client=storage_client,
                chunk_repo=chunk_repo,
                embedding_adapter=embedding_adapter,
                extraction_service=extraction_svc,
                chunking_service=chunking_svc,
            )

            try:
                processed_doc = await service.process_document_ingestion(
                    document_id=doc_uuid,
                    user_id=resolved_user_uuid,
                    raise_on_error=True,
                )
                doc_role = getattr(processed_doc, "document_role", None) or "lecture"
                if (
                    processed_doc.status == "embedded"
                    and isinstance(processed_doc.course_id, uuid.UUID)
                    and doc_role in ("syllabus", "textbook", "lecture")
                ):
                    from app.repositories.clo_repo import CLORepository

                    chapter_service = ChapterService(
                        course_repo=course_repo,
                        chapter_repo=ChapterRepository(session),
                        chunk_repo=chunk_repo,
                        summary_repo=CourseSummaryRepository(session),
                        clo_repo=CLORepository(session),
                        gemini_adapter=get_gemini_adapter(),
                        usage_logger=AIUsageLogger(repository=AIUsageRepository(session)),
                        sanitizer=get_prompt_sanitizer(),
                    )
                    try:
                        # QĐ #8 Phương án A: dựng khung chương 'pending' (0 token tóm tắt chi tiết) + trích CLO syllabus
                        await chapter_service.process_document_post_ingestion(processed_doc)
                    except Exception:
                        logger.exception(
                            "Post-ingestion chapter/syllabus processing failed for document %s",
                            document_id,
                        )
                await session.commit()
                if (
                    processed_doc.status == "embedded"
                    and isinstance(processed_doc.course_id, uuid.UUID)
                    and settings.notebooklm_fallback_enabled
                ):
                    try:
                        enqueue_notebooklm_sync(
                            course_id=processed_doc.course_id,
                            document_id=processed_doc.id,
                            action="upsert",
                            user_id=resolved_user_uuid,
                            idempotency_suffix=uuid.uuid4().hex[:12],
                        )
                    except Exception:
                        logger.warning(
                            "Failed to enqueue NotebookLM sync after ingestion for document %s",
                            document_id,
                        )
                return processed_doc.status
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
        final_status = loop.run_until_complete(_execute_ingestion())
        return {
            "document_id": document_id,
            "status": final_status,
        }
    except Exception:
        logger.exception("Task ingest_document_task failed for document %s", document_id)
        # Re-raise for Celery retry policy if transient
        raise


async def reembed_null_vectors_async(batch_size: int = 64) -> dict[str, int]:
    """Re-embed all document_chunks and questions whose embedding is NULL after vector migration."""
    from app.repositories.chunk_repo import DocumentChunkRepository
    from app.repositories.question_repo import QuestionRepository

    adapter = get_embedding_adapter()
    chunks_updated = 0
    questions_updated = 0

    async with async_session_factory() as session:
        chunk_repo = DocumentChunkRepository(session)
        question_repo = QuestionRepository(session)

        while True:
            rows = await chunk_repo.list_chunks_missing_embedding(limit=batch_size)
            if not rows:
                break
            vectors = await adapter.aembed_passages([r.content for r in rows])
            for row, vec in zip(rows, vectors, strict=False):
                row.embedding = vec
            await session.commit()
            chunks_updated += len(rows)

        while True:
            q_rows = await question_repo.list_questions_missing_embedding(limit=batch_size)
            if not q_rows:
                break
            q_vectors = await adapter.aembed_passages([q.content for q in q_rows])
            for q_row, q_vec in zip(q_rows, q_vectors, strict=False):
                q_row.question_embedding = q_vec
            await session.commit()
            questions_updated += len(q_rows)

    logger.info(
        "reembed_null_vectors_async finished: chunks=%d, questions=%d (model=%s, dim=%d)",
        chunks_updated,
        questions_updated,
        adapter.model,
        adapter.dimension,
    )
    return {
        "chunks_reembedded": chunks_updated,
        "questions_reembedded": questions_updated,
    }


def _reembed_missing_key(*args: Any, batch_size: int = 64, **_kwargs: Any) -> str:
    resolved_batch = args[0] if args and isinstance(args[0], int) else batch_size
    return f"reembed_missing:{resolved_batch}:{datetime.now(UTC).strftime('%Y%m%d%H%M')}"


def _stuck_scan_key(*args: Any, stale_minutes: int | None = None, **_kwargs: Any) -> str:
    resolved_stale = args[0] if args and isinstance(args[0], int) else stale_minutes
    now = datetime.now(UTC)
    bucket = f"{now.strftime('%Y%m%d%H')}{now.minute // 5:02d}"
    return f"stuck_scan:{resolved_stale or 'default'}:{bucket}"


@celery_app.task(
    name="app.worker.tasks.document_tasks.reembed_missing_vectors_task",
    queue="documents",
)
@idempotent_task(
    key_param=_reembed_missing_key,
    task_name="document.reembed_missing_vectors",
    ttl_seconds=1800,
)
def reembed_missing_vectors_task(batch_size: int = 64) -> dict[str, int]:
    """Celery worker task to re-embed all NULL pgvector rows after vector dimension migration."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            raise RuntimeError("Event loop is closed")
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(reembed_null_vectors_async(batch_size=batch_size))


async def _scan_stuck_document_tasks_async(
    stale_minutes: int | None = None,
    limit: int = 50,
) -> dict[str, int]:
    """Reset documents stuck in processing beyond STUCK_TASK_TIMEOUT_MINUTES and re-enqueue."""
    from app.clients.queue_client import get_queue_client
    from app.core.config import settings
    from app.repositories.document_repo import DocumentRepository
    from app.worker.idempotency import get_idempotency_guard

    timeout_mins = int(stale_minutes or settings.stuck_task_timeout_minutes)
    queue_client = get_queue_client()
    requeued = 0

    async with async_session_factory() as session:
        doc_repo = DocumentRepository(session)
        stuck_docs = await doc_repo.list_stuck_processing_documents(
            stale_minutes=timeout_mins,
            limit=limit,
        )
        for doc in stuck_docs:
            reset_doc = await doc_repo.requeue_stuck_document(doc.id)
            if reset_doc is not None:
                await session.commit()
                try:
                    get_idempotency_guard().release(
                        str(reset_doc.id), task_name="document_ingestion"
                    )
                except Exception as lock_exc:
                    logger.warning(
                        "Failed to release document_ingestion lock for stuck doc %s: %s",
                        reset_doc.id,
                        lock_exc,
                    )
                queue_client.enqueue_document_ingestion(
                    document_id=str(reset_doc.id),
                    user_id=str(reset_doc.user_id),
                )
                requeued += 1

    if requeued:
        logger.warning(
            "Stuck-Task Requeue Scanner recovered %d document(s) stuck > %d min.",
            requeued,
            timeout_mins,
        )
    return {"scanned": len(stuck_docs), "requeued": requeued}


@celery_app.task(
    name="app.worker.tasks.document_tasks.scan_stuck_document_tasks",
    queue="documents",
)
@idempotent_task(
    key_param=_stuck_scan_key,
    task_name="document.scan_stuck_tasks",
    ttl_seconds=240,
)
def scan_stuck_document_tasks(
    stale_minutes: int | None = None,
    limit: int = 50,
) -> dict[str, int]:
    """Periodic Stuck-Task Requeue Scanner (R-01 / §4.4.1)."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            raise RuntimeError("Event loop is closed")
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(
        _scan_stuck_document_tasks_async(stale_minutes=stale_minutes, limit=limit)
    )

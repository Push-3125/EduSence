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
from typing import Any

from app.clients.storage_client import get_storage_client
from app.core.config import settings
from app.core.database import async_session_factory
from app.providers.embedding_adapter import get_embedding_adapter
from app.providers.gemini_adapter import get_gemini_adapter
from app.providers.usage_logger import AIUsageLogger
from app.repositories.ai_usage_repo import AIUsageRepository
from app.repositories.chapter_repo import ChapterRepository
from app.repositories.chunk_repo import DocumentChunkRepository
from app.repositories.clo_repo import CLORepository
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
                doc_status = processed_doc.status
                doc_course_id = processed_doc.course_id
                doc_role = getattr(processed_doc, "document_role", None) or "lecture"
                # Commit embedded status & chunks first so any post-ingestion AI/logging error
                # can never roll back a successfully embedded document.
                await session.commit()

                if (
                    doc_status == "embedded"
                    and isinstance(doc_course_id, uuid.UUID)
                    and doc_role in ("syllabus", "lecture", "textbook")
                ):
                    await session.refresh(processed_doc)
                    chapter_service = ChapterService(
                        course_repo=course_repo,
                        chapter_repo=ChapterRepository(session),
                        chunk_repo=chunk_repo,
                        summary_repo=CourseSummaryRepository(session),
                        gemini_adapter=get_gemini_adapter() if doc_role == "syllabus" else None,
                        usage_logger=AIUsageLogger(repository=AIUsageRepository(session)),
                        sanitizer=get_prompt_sanitizer(),
                        clo_repo=CLORepository(session),
                        document_repo=doc_repo,
                    )
                    try:
                        if doc_role == "syllabus":
                            await chapter_service.process_document_post_ingestion(processed_doc)
                        else:
                            # 0-token chapter skeleton registration so newly uploaded docs
                            # are immediately linked to chapters & chunks without consuming AI quota.
                            await chapter_service.register_document_chapter_skeletons(processed_doc)
                        await session.commit()
                    except Exception:
                        await session.rollback()
                        logger.exception(
                            "Post-ingestion %s processing failed for document %s",
                            doc_role,
                            document_id,
                        )
                if (
                    doc_status == "embedded"
                    and isinstance(doc_course_id, uuid.UUID)
                    and settings.notebooklm_fallback_enabled
                ):
                    try:
                        enqueue_notebooklm_sync(
                            course_id=doc_course_id,
                            document_id=doc_uuid,
                            action="upsert",
                            user_id=resolved_user_uuid,
                            idempotency_suffix=uuid.uuid4().hex[:12],
                        )
                    except Exception:
                        logger.warning(
                            "Failed to enqueue NotebookLM sync after ingestion for document %s",
                            document_id,
                        )
                return doc_status
            except Exception:
                try:
                    await session.commit()
                except Exception:
                    await session.rollback()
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

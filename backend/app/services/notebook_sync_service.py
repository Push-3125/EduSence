"""Course NotebookLM Synchronization Service (Task 4.2).

Maintains strict 1-to-1 isolation between a student's course (`course_id`) and a
dedicated NotebookLM notebook (`notebook_id`) via `course_notebook_mappings`.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from app.clients.ai_client import RemoteNotebookLMClient, get_ai_client
from app.core.ai_types import sanitize_error_message
from app.core.interfaces import NotebookLMProviderProtocol
from app.repositories.chunk_repo import DocumentChunkRepository
from app.repositories.course_repo import CourseRepository
from app.repositories.document_repo import Document, DocumentRepository
from app.repositories.notebook_mapping_repo import (
    CourseNotebookMapping,
    NotebookMappingRepository,
)

logger = logging.getLogger("edusense.services.notebook_sync")


class NotebookSyncError(Exception):
    """Base error for NotebookLM course synchronization operations."""


class NotebookSyncService:
    """Orchestrates isolated 1-1 synchronization of course documents to NotebookLM."""

    def __init__(
        self,
        course_repo: CourseRepository,
        document_repo: DocumentRepository,
        chunk_repo: DocumentChunkRepository,
        mapping_repo: NotebookMappingRepository,
        notebooklm_provider: NotebookLMProviderProtocol | None = None,
    ) -> None:
        self.course_repo = course_repo
        self.document_repo = document_repo
        self.chunk_repo = chunk_repo
        self.mapping_repo = mapping_repo
        self.notebooklm_provider: Any = notebooklm_provider or RemoteNotebookLMClient(
            ai_client=get_ai_client()
        )

    async def _ensure_course_mapping(
        self,
        *,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        course_name: str,
        create_if_missing: bool,
    ) -> CourseNotebookMapping | None:
        """Load 1-1 course-to-notebook mapping, optionally creating an isolated NotebookLM notebook."""
        mapping = await self.mapping_repo.get_by_course_id(
            course_id=course_id,
            user_id=user_id,
        )
        if mapping is None:
            if not create_if_missing:
                return None
            mapping = await self.mapping_repo.get_or_create(
                course_id=course_id,
                user_id=user_id,
                notebook_id=None,
                sync_status="PENDING",
            )

        if not mapping.notebook_id and create_if_missing:
            nb_title = f"EduSense - {course_name.strip() or str(course_id)}"
            notebook_id = await self.notebooklm_provider.create_notebook(nb_title)
            mapping = await self.mapping_repo.upsert_mapping(
                course_id=course_id,
                user_id=user_id,
                notebook_id=notebook_id,
                sync_status="PENDING",
                error_message=None,
            )
        return mapping

    async def _build_clean_document_text(self, doc: Document) -> str:
        """Assemble cleaned document content from ordered document chunks."""
        chunks = await self.chunk_repo.get_chunks_by_document(doc.id)
        if not chunks:
            return ""
        parts = [c.content.strip() for c in chunks if c.content and c.content.strip()]
        return "\n\n".join(parts)

    async def sync_course_document(
        self,
        *,
        course_id: uuid.UUID,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        action: Literal["upsert", "delete"] = "upsert",
        notebook_source_id: str | None = None,
    ) -> dict[str, Any]:
        """Synchronize a single document upsert or delete into the course's isolated notebook."""
        course = await self.course_repo.get_by_id_and_user(
            course_id=course_id,
            user_id=user_id,
        )
        if course is None:
            raise NotebookSyncError(f"Course '{course_id}' not found for user '{user_id}'.")

        doc = await self.document_repo.get_by_id_and_user(
            document_id=document_id,
            user_id=user_id,
        )
        if action == "upsert" and doc is None:
            raise NotebookSyncError(f"Document '{document_id}' not found for user '{user_id}'.")

        try:
            mapping = await self._ensure_course_mapping(
                course_id=course_id,
                user_id=user_id,
                course_name=course.name,
                create_if_missing=(action == "upsert"),
            )
            if mapping is None or not mapping.notebook_id:
                return {
                    "course_id": str(course_id),
                    "document_id": str(document_id),
                    "action": action,
                    "status": "skipped",
                }

            notebook_id = mapping.notebook_id

            if action == "delete":
                effective_source_id = notebook_source_id or (
                    doc.notebook_source_id if doc is not None else None
                )
                if effective_source_id:
                    await self.notebooklm_provider.delete_source(
                        notebook_id=notebook_id,
                        source_id=effective_source_id,
                    )
                    if doc is not None and (
                        notebook_source_id is None or doc.course_id == course_id
                    ):
                        await self.document_repo.update_notebook_sync_status(
                            document_id=doc.id,
                            user_id=user_id,
                            sync_status="PENDING",
                            notebook_source_id=None,
                        )
                await self.mapping_repo.update_sync_status(
                    course_id=course_id,
                    user_id=user_id,
                    sync_status="SYNCED",
                    last_synced_at=datetime.now(UTC),
                    error_message=None,
                )
                return {
                    "course_id": str(course_id),
                    "document_id": str(document_id),
                    "notebook_id": notebook_id,
                    "notebook_source_id": effective_source_id,
                    "action": "delete",
                    "status": "SYNCED",
                }

            # Upsert document into isolated course notebook
            assert doc is not None
            clean_text = await self._build_clean_document_text(doc)
            if not clean_text:
                logger.info(
                    "Skipping NotebookLM sync for document %s: no extracted chunks available.",
                    document_id,
                )
                return {
                    "course_id": str(course_id),
                    "document_id": str(document_id),
                    "notebook_id": notebook_id,
                    "action": "upsert",
                    "status": "skipped",
                }

            if doc.notebook_source_id:
                try:
                    await self.notebooklm_provider.delete_source(
                        notebook_id=notebook_id,
                        source_id=doc.notebook_source_id,
                    )
                except Exception as del_exc:
                    logger.warning(
                        "Best-effort removal of old source %s in notebook %s failed: %s",
                        doc.notebook_source_id,
                        notebook_id,
                        sanitize_error_message(str(del_exc)),
                    )

            source_id = await self.notebooklm_provider.add_text_source(
                notebook_id=notebook_id,
                title=doc.title,
                content=clean_text,
            )
            now = datetime.now(UTC)
            await self.document_repo.update_notebook_sync_status(
                document_id=doc.id,
                user_id=user_id,
                sync_status="SYNCED",
                notebook_source_id=source_id,
            )
            await self.mapping_repo.update_sync_status(
                course_id=course_id,
                user_id=user_id,
                sync_status="SYNCED",
                notebook_id=notebook_id,
                last_synced_at=now,
                error_message=None,
            )
            return {
                "course_id": str(course_id),
                "document_id": str(document_id),
                "notebook_id": notebook_id,
                "notebook_source_id": source_id,
                "action": "upsert",
                "status": "SYNCED",
            }

        except Exception as exc:
            safe_err = sanitize_error_message(str(exc), max_length=500) or "NotebookLM sync failed"
            await self.mapping_repo.update_sync_status(
                course_id=course_id,
                user_id=user_id,
                sync_status="FAILED",
                error_message=safe_err,
            )
            if doc is not None and action == "upsert":
                await self.document_repo.update_notebook_sync_status(
                    document_id=doc.id,
                    user_id=user_id,
                    sync_status="FAILED",
                )
            raise

    async def sync_course(
        self,
        *,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> dict[str, Any]:
        """Synchronize all embedded documents belonging to a course into its isolated notebook."""
        course = await self.course_repo.get_by_id_and_user(
            course_id=course_id,
            user_id=user_id,
        )
        if course is None:
            raise NotebookSyncError(f"Course '{course_id}' not found for user '{user_id}'.")

        docs, _ = await self.document_repo.list_by_user(
            user_id=user_id,
            course_id=course_id,
            status="embedded",
            limit=200,
        )
        if not docs:
            return {
                "course_id": str(course_id),
                "synced_documents": 0,
                "status": "skipped",
            }

        synced_count = 0
        for doc in docs:
            res = await self.sync_course_document(
                course_id=course_id,
                document_id=doc.id,
                user_id=user_id,
                action="upsert",
            )
            if res.get("status") == "SYNCED":
                synced_count += 1

        return {
            "course_id": str(course_id),
            "synced_documents": synced_count,
            "status": "SYNCED" if synced_count > 0 else "skipped",
        }

    async def delete_course_notebook(
        self,
        *,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> bool:
        """Delete the NotebookLM notebook associated with a deleted course."""
        mapping = await self.mapping_repo.get_by_course_id(
            course_id=course_id,
            user_id=user_id,
        )
        if mapping is None:
            return False

        if mapping.notebook_id:
            await self.notebooklm_provider.delete_notebook(mapping.notebook_id)
        return await self.mapping_repo.delete_by_course_id(
            course_id=course_id,
            user_id=user_id,
        )


__all__ = [
    "NotebookSyncError",
    "NotebookSyncService",
]

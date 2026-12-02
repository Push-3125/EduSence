"""Tests for C4 Level 4 document pipeline, Stuck-Task Requeue Scanner, and 6-queue Celery routing."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.repositories.chunk_repo import ChunkIdGenerator
from app.services.document_service import DocumentService
from app.worker.celery_app import celery_app
from app.worker.tasks.document_tasks import _scan_stuck_document_tasks_async


def test_chunk_id_generator_is_deterministic_uuid5() -> None:
    """Same (document_id, chunk_index, content) always yields identical UUIDv5."""
    doc_id = uuid.uuid4()
    id1 = ChunkIdGenerator.generate(doc_id, 0, "Introduction to algorithms")
    id2 = ChunkIdGenerator.generate(doc_id, 0, "Introduction to algorithms")
    id3 = ChunkIdGenerator.generate(doc_id, 1, "Introduction to algorithms")
    assert id1 == id2
    assert id1 != id3
    assert id1.version == 5


@pytest.mark.asyncio
async def test_claim_for_processing_prevents_duplicate_worker_execution() -> None:
    """If claim_for_processing returns None, DocumentService skips processing cleanly."""
    doc_id = uuid.uuid4()
    user_id = uuid.uuid4()
    pending_doc = SimpleNamespace(
        id=doc_id,
        user_id=user_id,
        status="pending",
        storage_object_key="docs/test.pdf",
    )

    doc_repo = MagicMock()
    doc_repo.session = MagicMock()
    doc_repo.get_by_id_and_user = AsyncMock(return_value=pending_doc)
    doc_repo.claim_for_processing = AsyncMock(return_value=None)
    storage_client = MagicMock()

    svc = DocumentService(
        document_repo=doc_repo,
        course_repo=MagicMock(),
        storage_client=storage_client,
    )
    res = await svc.process_document_ingestion(document_id=doc_id, user_id=user_id)

    assert res is pending_doc
    doc_repo.claim_for_processing.assert_awaited_once_with(document_id=doc_id, user_id=user_id)
    storage_client.download_file.assert_not_called()


@pytest.mark.asyncio
async def test_stuck_task_requeue_scanner_recovers_stale_processing_documents() -> None:
    """Scanner resets stuck processing docs to pending and re-enqueues them via TaskQueueClient."""
    doc = SimpleNamespace(id=uuid.uuid4(), user_id=uuid.uuid4(), status="pending")

    fake_repo = MagicMock()
    fake_repo.list_stuck_processing_documents = AsyncMock(return_value=[doc])
    fake_repo.requeue_stuck_document = AsyncMock(return_value=doc)

    fake_session = AsyncMock()
    fake_cm = AsyncMock()
    fake_cm.__aenter__.return_value = fake_session
    fake_cm.__aexit__.return_value = None

    fake_queue = MagicMock()
    fake_queue.enqueue_document_ingestion = MagicMock(return_value="task-123")

    with (
        patch("app.worker.tasks.document_tasks.async_session_factory", return_value=fake_cm),
        patch("app.repositories.document_repo.DocumentRepository", return_value=fake_repo),
        patch("app.clients.queue_client.get_queue_client", return_value=fake_queue),
    ):
        result = await _scan_stuck_document_tasks_async(stale_minutes=15, limit=10)

    assert result == {"scanned": 1, "requeued": 1}
    fake_queue.enqueue_document_ingestion.assert_called_once_with(
        document_id=str(doc.id),
        user_id=str(doc.user_id),
    )


def test_celery_routes_cover_all_6_queues_and_stuck_scanner_schedule() -> None:
    """All 6 worker queues (default, documents, summaries, emails, subscriptions, ollama) are routed."""
    routed_queues = {cfg["queue"] for cfg in celery_app.conf.task_routes.values()}
    expected = {"default", "documents", "summaries", "emails", "subscriptions", "ollama"}
    assert expected.issubset(routed_queues)
    assert "scan-stuck-document-tasks" in celery_app.conf.beat_schedule


@pytest.mark.asyncio
async def test_question_bank_generate_endpoint_returns_http_202_and_job_id() -> None:
    """POST /api/v1/question-banks/generate queues background job and returns HTTP 202 + job_id."""
    import httpx
    from fastapi import FastAPI

    from app.api.v1.question_banks import router as qb_router
    from app.core.security import get_current_active_user
    from app.services.question_generation_service import get_question_service

    job_id = uuid.uuid4()
    fake_user = SimpleNamespace(
        id=uuid.uuid4(),
        email="student@test.edu",
        is_active=True,
        role="student",
        current_plan_code="pro",
    )
    fake_service = MagicMock()
    fake_service.enqueue_async_generation_job = AsyncMock(
        return_value={"job_id": job_id, "status": "queued", "progress": 0}
    )

    test_app = FastAPI()
    test_app.include_router(qb_router)
    test_app.dependency_overrides[get_current_active_user] = lambda: fake_user
    test_app.dependency_overrides[get_question_service] = lambda: fake_service

    transport = httpx.ASGITransport(app=test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post(
            "/api/v1/question-banks/generate",
            json={
                "document_id": str(uuid.uuid4()),
                "num_questions": 5,
                "question_type": "multiple_choice",
                "difficulty": "medium",
            },
        )
    assert res.status_code == 202
    body = res.json()
    assert body["success"] is True
    assert body["data"]["job_id"] == str(job_id)
    assert body["data"]["status"] == "queued"

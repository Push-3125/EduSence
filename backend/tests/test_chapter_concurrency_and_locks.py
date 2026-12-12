"""Tests for course advisory locking, HTTP 409 lock timeouts, target_chapter_id IDOR guard,
and effective_origin_mode fallback (Commit 2)."""

from __future__ import annotations

import asyncio
import logging
import os
import socket
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.clos import router as clos_router
from app.api.v1.courses import router as courses_router
from app.api.v1.documents import router as documents_router
from app.clients.storage_client import StorageError
from app.core.errors import ChapterLockRequiredError, ChapterLockTimeoutError
from app.core.security import get_current_active_user
from app.repositories import chapter_repo as chapter_repo_module
from app.repositories.chapter_repo import ChapterRepository, effective_origin_mode
from app.repositories.chunk_repo import DocumentChunkRepository
from app.repositories.clo_repo import CLORepository
from app.repositories.course_repo import CourseRepository
from app.services.auth_service import UserDTO
from app.services.chapter_service import (
    CHAPTER_GENERATING_STALE_SECONDS,
    DEFAULT_WORKER_LOCK_TIMEOUT_MS,
    ChapterAlreadyGeneratingError,
    ChapterConceptItem,
    ChapterDetailDTO,
    ChapterService,
    GeneratedChapterContent,
    TextbookTOCEntry,
    get_chapter_service,
)
from app.services.clo_service import CLOService, get_clo_service
from app.services.course_summary_service import get_course_summary_service
from app.services.document_service import (
    DocumentService,
    TargetChapterNotFoundError,
    get_document_service,
)


def _resolve_test_db_url() -> str | None:
    env_url = os.environ.get("TEST_DATABASE_URL")
    if env_url:
        return env_url
    try:
        socket.gethostbyname("postgres")
        return "postgresql+asyncpg://edusense:edusense_dev_password@postgres:5432/edusense_test"
    except OSError:
        return None


def _make_user_dto(user_id: uuid.UUID | None = None) -> UserDTO:
    return UserDTO(
        id=user_id or uuid.uuid4(),
        email="student@edusense.vn",
        full_name="Test Student",
        role="student",
        current_plan_code="free",
        is_active=True,
        is_email_verified=True,
        created_at=datetime.now(UTC),
    )


def _make_chapter_obj(
    *,
    course_id: uuid.UUID,
    user_id: uuid.UUID,
    chapter_id: uuid.UUID | None = None,
    chapter_index: int = 1,
    title: str = "Chuong 1",
    source_document_id: uuid.UUID | None = None,
    source_mode: str = "lecture_1to1",
    origin_mode: str | None = "lecture_1to1",
    status: str = "ready",
) -> Any:
    now = datetime.now(UTC)
    return SimpleNamespace(
        id=chapter_id or uuid.uuid4(),
        course_id=course_id,
        user_id=user_id,
        source_document_id=source_document_id,
        chapter_index=chapter_index,
        title=title,
        short_description="Short desc",
        detailed_summary="Detailed summary",
        key_topics=["Topic A"],
        key_concepts=[{"term": "Term", "definition": "Def"}],
        start_page=1,
        end_page=5,
        start_chunk_index=0,
        end_chunk_index=1,
        source_mode=source_mode,
        origin_mode=origin_mode,
        status=status,
        created_at=now,
        updated_at=now,
        is_edited=False,
        clo_ids=[],
        summary_scope_mode="chapter_current",
    )


def _make_document_obj(
    *,
    user_id: uuid.UUID,
    course_id: uuid.UUID | None,
    doc_id: uuid.UUID | None = None,
    target_chapter_id: uuid.UUID | None = None,
) -> Any:
    now = datetime.now(UTC)
    return SimpleNamespace(
        id=doc_id or uuid.uuid4(),
        user_id=user_id,
        course_id=course_id,
        title="Lecture 1",
        original_file_name="lecture1.pdf",
        storage_object_key="documents/test/lecture1.pdf",
        file_type="application/pdf",
        file_size_bytes=128,
        page_count=1,
        status="pending",
        total_chunks=0,
        chunks_processed=0,
        processing_error_code=None,
        document_role="lecture",
        target_chapter_id=target_chapter_id,
        notebook_source_id=None,
        notebook_sync_status="PENDING",
        created_at=now,
        updated_at=now,
        download_url=None,
        tags=[],
        is_scanned_pdf=False,
        scan_warning=None,
    )


# ---------------------------------------------------------------------------
# Unit tests: effective_origin_mode helper
# ---------------------------------------------------------------------------


def test_effective_origin_mode_fallback_and_explicit() -> None:
    """Verify NULL origin_mode falls back to source_mode while explicit origin_mode wins."""
    legacy_row = SimpleNamespace(origin_mode=None, source_mode="lecture_1to1")
    promoted_row = SimpleNamespace(origin_mode="syllabus_outline", source_mode="textbook_toc")
    empty_row = SimpleNamespace(origin_mode=None, source_mode=None)

    assert effective_origin_mode(legacy_row) == "lecture_1to1"
    assert effective_origin_mode(promoted_row) == "syllabus_outline"
    assert effective_origin_mode(empty_row) == "lecture_1to1"


# ---------------------------------------------------------------------------
# Spy tests: locking order & non-blocking LLM calls
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_edit_chapter_summary_acquires_course_lock_before_update() -> None:
    """edit_chapter_summary must acquire course lock with 3000ms timeout before chapter update."""
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    chapter_id = uuid.uuid4()
    events: list[tuple[str, Any]] = []

    course = SimpleNamespace(id=course_id, user_id=user_id, name="Test Course")
    chapter = _make_chapter_obj(
        course_id=course_id,
        user_id=user_id,
        chapter_id=chapter_id,
        source_document_id=None,
    )

    course_repo = MagicMock()
    course_repo.get_by_id_and_user = AsyncMock(return_value=course)

    chapter_repo = MagicMock()

    async def _lock(cid: uuid.UUID, *, lock_timeout_ms: int | None = None) -> None:
        events.append(("acquire_lock", (cid, lock_timeout_ms)))

    async def _get_ch(**kwargs: Any) -> Any:
        events.append(("get_chapter", kwargs["chapter_id"]))
        return chapter

    async def _update(ch: Any, **updates: Any) -> Any:
        events.append(("update", set(updates.keys())))
        for k, v in updates.items():
            setattr(ch, k, v)
        return ch

    chapter_repo.acquire_course_lock = AsyncMock(side_effect=_lock)
    chapter_repo.get_by_course_and_id = AsyncMock(side_effect=_get_ch)
    chapter_repo.update = AsyncMock(side_effect=_update)

    svc = ChapterService(course_repo=course_repo, chapter_repo=chapter_repo)
    dto = await svc.edit_chapter_summary(
        user_id=user_id,
        course_id=course_id,
        chapter_id=chapter_id,
        short_description="Updated summary",
    )

    assert isinstance(dto, ChapterDetailDTO)
    assert [e[0] for e in events] == ["acquire_lock", "get_chapter", "update"]
    assert events[0][1] == (course_id, 3000)


@pytest.mark.asyncio
async def test_summarize_chapter_locks_only_during_final_db_write_outside_llm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """summarize_chapter must run LLM summary outside the advisory lock and lock DB persistence."""
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    chapter_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    events: list[str] = []

    course = SimpleNamespace(id=course_id, user_id=user_id, name="Test Course")
    chapter = _make_chapter_obj(
        course_id=course_id,
        user_id=user_id,
        chapter_id=chapter_id,
        source_document_id=doc_id,
        status="pending",
    )
    chunks = [SimpleNamespace(id=uuid.uuid4(), chunk_index=0, page_number=1, content="Noi dung chuong 1.")]

    course_repo = MagicMock()
    course_repo.get_by_id_and_user = AsyncMock(return_value=course)

    chunk_repo = MagicMock()
    chunk_repo.get_text_chunks_by_document = AsyncMock(return_value=chunks)

    chapter_repo = MagicMock()
    chapter_repo.get_by_course_and_id = AsyncMock(return_value=chapter)
    chapter_repo.list_by_source_document = AsyncMock(return_value=[chapter])

    async def _lock(cid: uuid.UUID, *, lock_timeout_ms: int | None = None) -> None:
        assert cid == course_id
        assert lock_timeout_ms == 3000
        events.append("acquire_lock")

    async def _update(ch: Any, **updates: Any) -> Any:
        if updates.get("status") == "generating":
            events.append("update_generating")
        else:
            events.append("update_final")
        for k, v in updates.items():
            setattr(ch, k, v)
        return ch

    async def _commit() -> None:
        events.append("commit")

    chapter_repo.session = SimpleNamespace(commit=_commit)
    chapter_repo.acquire_course_lock = AsyncMock(side_effect=_lock)
    chapter_repo.update = AsyncMock(side_effect=_update)

    svc = ChapterService(
        course_repo=course_repo,
        chapter_repo=chapter_repo,
        chunk_repo=chunk_repo,
    )
    monkeypatch.setattr(svc, "_sync_course_summary_chapters", AsyncMock())

    async def _fake_llm(**kwargs: Any) -> tuple[GeneratedChapterContent, str, float, str]:
        del kwargs
        events.append("llm_summary")
        generated = GeneratedChapterContent(
            title="Chuong 1",
            short_description="Mo ta ngan",
            detailed_summary="Tom tat chi tiet",
            key_topics=["Chu de 1"],
            key_concepts=[ChapterConceptItem(concept="Khai niem", definition="Dinh nghia")],
        )
        return generated, "ready", 0.9, "high"

    monkeypatch.setattr(svc, "_generate_chapter_summary", _fake_llm)

    detail = await svc.summarize_chapter(
        user_id=user_id,
        course_id=course_id,
        chapter_id=chapter_id,
    )

    assert detail.status == "ready"
    assert events == [
        "acquire_lock",
        "update_generating",
        "commit",
        "llm_summary",
        "acquire_lock",
        "update_final",
    ]


@pytest.mark.asyncio
async def test_process_lecture_and_textbook_lock_ordering_and_origin_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Worker flows acquire unlimited course lock before mutating chapters and set origin_mode."""
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    course = SimpleNamespace(id=course_id, user_id=user_id, name="Test Course")

    # 1. Lecture 1-to-1
    doc_lecture = _make_document_obj(user_id=user_id, course_id=course_id)
    chunks_lecture = [SimpleNamespace(id=uuid.uuid4(), chunk_index=0, page_number=1, content="Slide 1")]
    lecture_events: list[str] = []
    captured_lecture_origin: list[str | None] = []

    lecture_chapter_repo = MagicMock()
    lecture_chapter_repo.session = None

    async def _lecture_lock(cid: uuid.UUID, *, lock_timeout_ms: int | None = None) -> None:
        assert cid == course_id
        assert lock_timeout_ms == DEFAULT_WORKER_LOCK_TIMEOUT_MS
        lecture_events.append("acquire_lock")

    async def _lecture_list_by_doc(**kwargs: Any) -> list[Any]:
        del kwargs
        lecture_events.append("list_by_source_document")
        return []

    async def _lecture_next_idx(**kwargs: Any) -> int:
        del kwargs
        lecture_events.append("get_next_chapter_index")
        return 1

    async def _lecture_upsert(*, origin_mode: str | None = None, **kwargs: Any) -> Any:
        lecture_events.append("upsert_chapter")
        captured_lecture_origin.append(origin_mode)
        return _make_chapter_obj(
            course_id=course_id,
            user_id=user_id,
            chapter_index=kwargs["chapter_index"],
            title=kwargs["title"],
            source_document_id=kwargs["source_document_id"],
            source_mode=kwargs["source_mode"],
            origin_mode=origin_mode,
        )

    lecture_chapter_repo.acquire_course_lock = AsyncMock(side_effect=_lecture_lock)
    lecture_chapter_repo.list_by_source_document = AsyncMock(side_effect=_lecture_list_by_doc)
    lecture_chapter_repo.get_next_chapter_index = AsyncMock(side_effect=_lecture_next_idx)
    lecture_chapter_repo.upsert_chapter = _lecture_upsert

    lecture_chunk_repo = MagicMock()

    async def _assign_lecture_chunks(**kwargs: Any) -> None:
        del kwargs
        lecture_events.append("assign_chunks")

    lecture_chunk_repo.assign_chapter_to_document_chunks = AsyncMock(side_effect=_assign_lecture_chunks)

    svc_lecture = ChapterService(
        course_repo=MagicMock(),
        chapter_repo=lecture_chapter_repo,
        chunk_repo=lecture_chunk_repo,
    )
    created_lecture = await svc_lecture._process_lecture_document(course, doc_lecture, chunks_lecture)

    assert len(created_lecture) == 1
    assert captured_lecture_origin == ["lecture_1to1"]
    assert lecture_events == [
        "acquire_lock",
        "list_by_source_document",
        "get_next_chapter_index",
        "upsert_chapter",
        "assign_chunks",
    ]

    # 2. Textbook TOC: extract LLM outside lock, then acquire unlimited lock for DB writes
    doc_tb = _make_document_obj(user_id=user_id, course_id=course_id)
    chunks_tb = [
        SimpleNamespace(id=uuid.uuid4(), chunk_index=0, page_number=1, content="Ch1"),
        SimpleNamespace(id=uuid.uuid4(), chunk_index=1, page_number=2, content="Ch1 cont"),
    ]
    tb_events: list[str] = []
    captured_tb_origin: list[str | None] = []

    tb_chapter_repo = MagicMock()
    tb_chapter_repo.session = None

    async def _tb_lock(cid: uuid.UUID, *, lock_timeout_ms: int | None = None) -> None:
        assert cid == course_id
        assert lock_timeout_ms == DEFAULT_WORKER_LOCK_TIMEOUT_MS
        tb_events.append("acquire_lock")

    async def _tb_list_by_doc(**kwargs: Any) -> list[Any]:
        del kwargs
        tb_events.append("list_by_source_document")
        return []

    async def _tb_next_idx(**kwargs: Any) -> int:
        del kwargs
        tb_events.append("get_next_chapter_index")
        return 1

    async def _tb_upsert(*, origin_mode: str | None = None, **kwargs: Any) -> Any:
        tb_events.append("upsert_chapter")
        captured_tb_origin.append(origin_mode)
        return _make_chapter_obj(
            course_id=course_id,
            user_id=user_id,
            chapter_index=kwargs["chapter_index"],
            title=kwargs["title"],
            source_document_id=kwargs["source_document_id"],
            source_mode=kwargs["source_mode"],
            origin_mode=origin_mode,
        )

    tb_chapter_repo.acquire_course_lock = AsyncMock(side_effect=_tb_lock)
    tb_chapter_repo.list_by_source_document = AsyncMock(side_effect=_tb_list_by_doc)
    tb_chapter_repo.get_next_chapter_index = AsyncMock(side_effect=_tb_next_idx)
    tb_chapter_repo.upsert_chapter = _tb_upsert

    tb_chunk_repo = MagicMock()

    async def _assign_tb_chunks(**kwargs: Any) -> None:
        del kwargs
        tb_events.append("assign_chunks")

    tb_chunk_repo.assign_chapter_to_document_chunks = AsyncMock(side_effect=_assign_tb_chunks)

    svc_tb = ChapterService(
        course_repo=MagicMock(),
        chapter_repo=tb_chapter_repo,
        chunk_repo=tb_chunk_repo,
    )

    async def _fake_toc(**kwargs: Any) -> list[TextbookTOCEntry]:
        del kwargs
        tb_events.append("extract_toc_llm")
        return [TextbookTOCEntry(title="Chuong 1: Nhap mon", start_chunk_index=0, end_chunk_index=1)]

    monkeypatch.setattr(svc_tb, "_extract_textbook_toc", _fake_toc)
    created_tb = await svc_tb._process_textbook_document(course, doc_tb, chunks_tb)

    assert len(created_tb) == 1
    assert captured_tb_origin == ["textbook_toc"]
    assert tb_events == [
        "extract_toc_llm",
        "acquire_lock",
        "list_by_source_document",
        "get_next_chapter_index",
        "upsert_chapter",
        "assign_chunks",
    ]


@pytest.mark.asyncio
async def test_document_upload_target_chapter_idor_and_lock_before_minio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """upload_document locks course & enforces target_chapter_id ownership before MinIO upload."""
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    target_chapter_id = uuid.uuid4()
    other_chapter_id = uuid.uuid4()
    events: list[str] = []

    monkeypatch.setattr(
        "app.clients.queue_client.get_queue_client",
        lambda: SimpleNamespace(enqueue_document_ingestion=lambda *_args, **_kwargs: None),
    )

    course = SimpleNamespace(id=course_id, user_id=user_id, name="Test Course")
    chapter = _make_chapter_obj(course_id=course_id, user_id=user_id, chapter_id=target_chapter_id)

    course_repo = MagicMock()
    course_repo.get_by_id_and_user = AsyncMock(return_value=course)

    chapter_repo = MagicMock()

    async def _lock(cid: uuid.UUID, *, lock_timeout_ms: int | None = None) -> None:
        assert cid == course_id
        assert lock_timeout_ms == 3000
        events.append("acquire_lock")

    async def _get_ch(*, course_id: uuid.UUID, chapter_id: uuid.UUID, user_id: uuid.UUID) -> Any:
        events.append("check_target_chapter")
        if course_id == course.id and chapter_id == target_chapter_id and user_id == course.user_id:
            return chapter
        return None

    chapter_repo.acquire_course_lock = AsyncMock(side_effect=_lock)
    chapter_repo.get_by_course_and_id = AsyncMock(side_effect=_get_ch)

    storage_client = MagicMock()

    def _upload_file(**kwargs: Any) -> None:
        del kwargs
        events.append("minio_upload")

    storage_client.upload_file = MagicMock(side_effect=_upload_file)

    created_kwargs_list: list[dict[str, Any]] = []

    class _FakeDocumentRepo:
        session = None

        async def create(self, **kwargs: Any) -> Any:
            events.append("db_create")
            created_kwargs_list.append(kwargs)
            return _make_document_obj(
                user_id=kwargs["user_id"],
                course_id=kwargs["course_id"],
                doc_id=kwargs["id"],
                target_chapter_id=kwargs.get("target_chapter_id"),
            )

    svc = DocumentService(
        document_repo=_FakeDocumentRepo(),  # type: ignore[arg-type]
        course_repo=course_repo,
        storage_client=storage_client,
        chapter_repo=chapter_repo,
    )

    pdf_payload = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"
    dto = await svc.upload_document(
        user_id=user_id,
        file=("slide1.pdf", pdf_payload, "application/pdf"),
        course_id=course_id,
        target_chapter_id=target_chapter_id,
    )

    assert dto.target_chapter_id == target_chapter_id
    assert created_kwargs_list[0]["target_chapter_id"] == target_chapter_id
    # Item 1: upload must NEVER acquire DB lock across slow MinIO I/O
    chapter_repo.acquire_course_lock.assert_not_awaited()
    assert events == ["check_target_chapter", "minio_upload", "db_create"]

    # Cross-course or cross-user target_chapter_id must raise TargetChapterNotFoundError before MinIO
    events.clear()
    storage_client.upload_file.reset_mock()
    with pytest.raises(TargetChapterNotFoundError):
        await svc.upload_document(
            user_id=user_id,
            file=("slide2.pdf", pdf_payload, "application/pdf"),
            course_id=course_id,
            target_chapter_id=other_chapter_id,
        )
    storage_client.upload_file.assert_not_called()
    chapter_repo.acquire_course_lock.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_document_acquires_lock_commits_db_then_deletes_minio() -> None:
    """delete_document must lock course, delete & commit DB (releasing lock), then delete MinIO."""
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    doc = _make_document_obj(user_id=user_id, course_id=course_id)
    events: list[str] = []

    doc_repo = MagicMock()
    get_call_count = 0

    async def _get_doc(**kwargs: Any) -> Any:
        nonlocal get_call_count
        del kwargs
        get_call_count += 1
        if get_call_count >= 2:
            events.append("get_doc_under_lock")
        return doc

    doc_repo.get_by_id_and_user = AsyncMock(side_effect=_get_doc)

    async def _db_delete(d: Any) -> None:
        del d
        events.append("db_delete")

    async def _db_commit() -> None:
        events.append("db_commit")

    doc_repo.delete = AsyncMock(side_effect=_db_delete)
    doc_repo.session = SimpleNamespace(commit=_db_commit)

    storage_client = MagicMock()
    storage_client.delete_file = MagicMock(side_effect=lambda _key: events.append("minio_delete"))

    chapter_repo = MagicMock()

    async def _lock(cid: uuid.UUID, *, lock_timeout_ms: int | None = None) -> None:
        assert cid == course_id
        assert lock_timeout_ms == 3000
        events.append("acquire_lock")

    chapter_repo.acquire_course_lock = AsyncMock(side_effect=_lock)

    svc = DocumentService(
        document_repo=doc_repo,
        course_repo=MagicMock(),
        storage_client=storage_client,
        chapter_repo=chapter_repo,
    )
    await svc.delete_document(document_id=doc.id, user_id=user_id)
    assert events == ["acquire_lock", "get_doc_under_lock", "db_delete", "db_commit", "minio_delete"]

    # Lock timeout must abort BEFORE touching PostgreSQL or MinIO
    storage_client.delete_file.reset_mock()
    doc_repo.delete.reset_mock()
    chapter_repo.acquire_course_lock = AsyncMock(side_effect=ChapterLockTimeoutError("locked"))
    with pytest.raises(ChapterLockTimeoutError):
        await svc.delete_document(document_id=doc.id, user_id=user_id)
    storage_client.delete_file.assert_not_called()
    doc_repo.delete.assert_not_awaited()

    # DB failure during delete/commit must NEVER delete binary from MinIO
    events.clear()
    storage_client.delete_file.reset_mock()
    chapter_repo.acquire_course_lock = AsyncMock(side_effect=_lock)
    doc_repo.session = SimpleNamespace(commit=AsyncMock(side_effect=RuntimeError("db commit failed")))
    with pytest.raises(RuntimeError, match="db commit failed"):
        await svc.delete_document(document_id=doc.id, user_id=user_id)
    storage_client.delete_file.assert_not_called()

    # Best-effort MinIO delete error after DB commit must not fail the delete operation
    doc_repo.session = SimpleNamespace(commit=AsyncMock())
    storage_client.delete_file = MagicMock(side_effect=StorageError("minio unavailable"))
    await svc.delete_document(document_id=doc.id, user_id=user_id)
    storage_client.delete_file.assert_called_once_with(doc.storage_object_key)


# ---------------------------------------------------------------------------
# Router HTTP 409 / 404 / 422 tests across chapter, CLO, summary, and document endpoints
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_chapter_and_document_routes_return_409_404_422() -> None:
    """Verify HTTP 409 on lock timeout, 404 on target chapter IDOR, and 422 on invalid UUID."""
    app = FastAPI()
    app.include_router(courses_router)
    app.include_router(clos_router)
    app.include_router(documents_router)

    actor = _make_user_dto()
    course_id = uuid.uuid4()
    chapter_id = uuid.uuid4()
    doc_id = uuid.uuid4()

    mock_chapter_svc = MagicMock()
    mock_chapter_svc.summarize_chapter = AsyncMock(side_effect=ChapterLockTimeoutError("busy summarize"))
    mock_chapter_svc.edit_chapter_summary = AsyncMock(side_effect=ChapterLockTimeoutError("busy edit"))

    mock_clo_svc = MagicMock()
    mock_clo_svc.set_chapter_clos = AsyncMock(side_effect=ChapterLockTimeoutError("busy set_chapter_clos"))
    mock_clo_svc.auto_map_clos_to_chapters = AsyncMock(
        side_effect=ChapterLockTimeoutError("busy auto_map")
    )

    mock_summary_svc = MagicMock()
    mock_summary_svc.generate_or_update_summary = AsyncMock(
        side_effect=ChapterLockTimeoutError("busy summary")
    )

    mock_doc_svc = MagicMock()
    mock_doc_svc.upload_document = AsyncMock(
        return_value=_make_document_obj(
            user_id=actor.id,
            course_id=course_id,
            doc_id=doc_id,
            target_chapter_id=chapter_id,
        )
    )
    mock_doc_svc.delete_document = AsyncMock(side_effect=ChapterLockTimeoutError("busy delete"))

    app.dependency_overrides[get_current_active_user] = lambda: actor
    app.dependency_overrides[get_chapter_service] = lambda: mock_chapter_svc
    app.dependency_overrides[get_clo_service] = lambda: mock_clo_svc
    app.dependency_overrides[get_course_summary_service] = lambda: mock_summary_svc
    app.dependency_overrides[get_document_service] = lambda: mock_doc_svc

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Summarize chapter lock timeout -> 409; already generating -> 409
        r_sum = await client.post(
            f"/api/v1/courses/{course_id}/chapters/{chapter_id}/summarize",
            json={"confirm_overwrite": False},
        )
        assert r_sum.status_code == 409, r_sum.text

        mock_chapter_svc.summarize_chapter = AsyncMock(
            side_effect=ChapterAlreadyGeneratingError("already generating")
        )
        r_gen_409 = await client.post(
            f"/api/v1/courses/{course_id}/chapters/{chapter_id}/summarize",
            json={"confirm_overwrite": False},
        )
        assert r_gen_409.status_code == 409, r_gen_409.text

        # 2. Edit chapter summary lock timeout -> 409
        r_edit = await client.patch(
            f"/api/v1/courses/{course_id}/chapters/{chapter_id}/summary",
            json={"short_description": "new"},
        )
        assert r_edit.status_code == 409, r_edit.text

        # 3. CLO mapping & course summary sync lock timeouts -> 409
        r_set_clos = await client.put(
            f"/api/v1/courses/{course_id}/chapters/{chapter_id}/clos",
            json={"clo_ids": []},
        )
        assert r_set_clos.status_code == 409, r_set_clos.text

        r_auto_map = await client.post(f"/api/v1/courses/{course_id}/clos/auto-map")
        assert r_auto_map.status_code == 409, r_auto_map.text

        r_course_summary = await client.post(
            f"/api/v1/courses/{course_id}/summary",
            json={"summary_scope_mode": "document_outline"},
        )
        assert r_course_summary.status_code == 409, r_course_summary.text

        # 4. Delete document lock timeout -> 409
        r_del = await client.delete(f"/api/v1/documents/{doc_id}")
        assert r_del.status_code == 409, r_del.text

        # 5. Upload document invalid target_chapter_id UUID -> 422
        r_bad_uuid = await client.post(
            "/api/v1/documents/upload",
            data={"course_id": str(course_id), "target_chapter_id": "not-a-uuid"},
            files={"file": ("doc.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")},
        )
        assert r_bad_uuid.status_code == 422, r_bad_uuid.text

        r_zero_uuid = await client.post(
            "/api/v1/documents/upload",
            data={
                "course_id": str(course_id),
                "target_chapter_id": "00000000-0000-0000-0000-000000000000",
            },
            files={"file": ("doc.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")},
        )
        assert r_zero_uuid.status_code == 422, r_zero_uuid.text

        # 6. Upload document succeeds without lock -> 201 and returns target_chapter_id
        r_up_ok = await client.post(
            "/api/v1/documents/upload",
            data={"course_id": str(course_id), "target_chapter_id": str(chapter_id)},
            files={"file": ("doc.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")},
        )
        assert r_up_ok.status_code == 201, r_up_ok.text
        assert r_up_ok.json()["data"]["target_chapter_id"] == str(chapter_id)

        # 7. Upload document TargetChapterNotFoundError (IDOR) -> 404
        mock_doc_svc.upload_document = AsyncMock(side_effect=TargetChapterNotFoundError("not found"))
        r_up_404 = await client.post(
            "/api/v1/documents/upload",
            data={"course_id": str(course_id), "target_chapter_id": str(chapter_id)},
            files={"file": ("doc.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")},
        )
        assert r_up_404.status_code == 404, r_up_404.text


# ---------------------------------------------------------------------------
# Real PostgreSQL 16 concurrency & upsert tests
# ---------------------------------------------------------------------------


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_postgres_course_advisory_lock_ordering_timeout_cross_course_and_upsert() -> None:
    """Verify real PostgreSQL 16 advisory lock serialization, 55P03 timeout, cross-course
    independence, and upsert_chapter preserving existing non-null origin_mode."""
    db_url = _resolve_test_db_url()
    if not db_url:
        if os.environ.get("REQUIRE_POSTGRES_TESTS") == "1":
            pytest.fail("REQUIRE_POSTGRES_TESTS=1 but PostgreSQL test database URL is unavailable")
        pytest.skip("PostgreSQL test database unavailable")

    engine = create_async_engine(db_url, pool_pre_ping=True)
    user_id = uuid.uuid4()
    course_a_id = uuid.uuid4()
    course_b_id = uuid.uuid4()

    try:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    """
                    INSERT INTO users (id, email, password_hash, is_active, is_email_verified, current_plan_code)
                    VALUES (:uid, :email, 'hash', true, true, 'free')
                    """
                ),
                {"uid": user_id, "email": f"locktest_{user_id.hex[:8]}@edusense.test"},
            )
            await conn.execute(
                text(
                    """
                    INSERT INTO courses (id, user_id, name, status)
                    VALUES (:cid_a, :uid, 'Course Lock A', 'active'),
                           (:cid_b, :uid, 'Course Lock B', 'active')
                    """
                ),
                {"cid_a": course_a_id, "cid_b": course_b_id, "uid": user_id},
            )

        # 1. Two-connection ordering test with asyncio.Event + cross-course non-blocking + 55P03 timeout
        events: list[str] = []
        a_acquired = asyncio.Event()
        allow_a_release = asyncio.Event()

        async def _holder_a() -> None:
            async with AsyncSession(engine, expire_on_commit=False) as session_a:
                async with session_a.begin():
                    repo_a = ChapterRepository(session_a)
                    await repo_a.acquire_course_lock(course_a_id)
                    events.append("A_locked")
                    a_acquired.set()
                    await allow_a_release.wait()

        async def _waiter_b() -> None:
            await a_acquired.wait()
            async with AsyncSession(engine, expire_on_commit=False) as session_b:
                async with session_b.begin():
                    repo_b = ChapterRepository(session_b)
                    await repo_b.acquire_course_lock(course_a_id)
                    events.append("B_locked")

        task_a = asyncio.create_task(_holder_a())
        task_b = asyncio.create_task(_waiter_b())
        await a_acquired.wait()
        await asyncio.sleep(0.15)
        assert events == ["A_locked"]

        # 1a. Cross-course B succeeds immediately without blocking while course A is locked
        async with AsyncSession(engine, expire_on_commit=False) as session_other:
            async with session_other.begin():
                repo_other = ChapterRepository(session_other)
                await repo_other.acquire_course_lock(course_b_id, lock_timeout_ms=200)
                restored_timeout = (
                    await session_other.execute(text("SELECT current_setting('lock_timeout')"))
                ).scalar_one()
                assert restored_timeout in ("0", "0ms")

        # 1b. Same-course short timeout triggers SQLSTATE 55P03 -> ChapterLockTimeoutError
        async with AsyncSession(engine, expire_on_commit=False) as session_timeout:
            async with session_timeout.begin():
                repo_timeout = ChapterRepository(session_timeout)
                with pytest.raises(ChapterLockTimeoutError):
                    await repo_timeout.acquire_course_lock(course_a_id, lock_timeout_ms=150)

        events.append("A_releasing")
        allow_a_release.set()
        await asyncio.gather(task_a, task_b)
        assert events == ["A_locked", "A_releasing", "B_locked"]

        # 2. Real Postgres upsert_chapter requires lock, preserves existing non-null origin_mode & backfills NULL
        async with AsyncSession(engine, expire_on_commit=False) as session_u:
            async with session_u.begin():
                repo_u = ChapterRepository(session_u)
                with pytest.raises(ChapterLockRequiredError):
                    await repo_u.upsert_chapter(
                        course_id=course_a_id,
                        user_id=user_id,
                        chapter_index=1,
                        title="Unlocked Chapter",
                    )

                await repo_u.acquire_course_lock(course_a_id)
                ch1 = await repo_u.upsert_chapter(
                    course_id=course_a_id,
                    user_id=user_id,
                    chapter_index=1,
                    title="Syllabus Chapter 1",
                    source_mode="syllabus_outline",
                    origin_mode="syllabus_outline",
                    status="pending",
                )
                assert ch1.origin_mode == "syllabus_outline"

                ch2 = await repo_u.upsert_chapter(
                    course_id=course_a_id,
                    user_id=user_id,
                    chapter_index=1,
                    title="Promoted Textbook Chapter 1",
                    source_mode="textbook_toc",
                    origin_mode="textbook_toc",
                    status="pending",
                )
                assert ch2.source_mode == "textbook_toc"
                assert ch2.origin_mode == "syllabus_outline"
                assert effective_origin_mode(ch2) == "syllabus_outline"

                # Simulate legacy/rollback NULL origin_mode row -> helper falls back, upsert backfills
                await session_u.execute(
                    text("UPDATE course_chapters SET origin_mode = NULL WHERE id = :chid"),
                    {"chid": ch2.id},
                )
                await session_u.refresh(ch2)
                assert ch2.origin_mode is None
                assert effective_origin_mode(ch2) == "textbook_toc"

                ch3 = await repo_u.upsert_chapter(
                    course_id=course_a_id,
                    user_id=user_id,
                    chapter_index=1,
                    title="Backfilled Chapter 1",
                    source_mode="lecture_1to1",
                    origin_mode="lecture_1to1",
                    status="pending",
                )
                assert ch3.origin_mode == "lecture_1to1"
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": user_id})
        await engine.dispose()


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_postgres_lock_guard_expire_all_and_production_fallback(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify runtime lock guard across all write ops, session reset after commit/rollback,
    expire_all() invalidating pre-lock ORM snapshots, and production warning-only mode."""
    db_url = _resolve_test_db_url()
    if not db_url:
        if os.environ.get("REQUIRE_POSTGRES_TESTS") == "1":
            pytest.fail("REQUIRE_POSTGRES_TESTS=1 but PostgreSQL test database URL is unavailable")
        pytest.skip("PostgreSQL test database unavailable")

    engine = create_async_engine(db_url, pool_pre_ping=True)
    user_id = uuid.uuid4()
    course_a_id = uuid.uuid4()
    course_b_id = uuid.uuid4()
    doc_id = uuid.uuid4()

    try:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    """
                    INSERT INTO users (id, email, password_hash, is_active, is_email_verified, current_plan_code)
                    VALUES (:uid, :email, 'hash', true, true, 'free')
                    """
                ),
                {"uid": user_id, "email": f"guardtest_{user_id.hex[:8]}@edusense.test"},
            )
            await conn.execute(
                text(
                    """
                    INSERT INTO courses (id, user_id, name, status)
                    VALUES (:cid_a, :uid, 'Guard Course A', 'active'),
                           (:cid_b, :uid, 'Guard Course B', 'active')
                    """
                ),
                {"cid_a": course_a_id, "cid_b": course_b_id, "uid": user_id},
            )
            await conn.execute(
                text(
                    """
                    INSERT INTO documents (
                      id, user_id, course_id, title, original_file_name,
                      storage_object_key, file_type, file_size_bytes, status, document_role
                    )
                    VALUES (
                      :did, :uid, :cid_a, 'Guard Doc', 'guard.pdf',
                      'documents/guard.pdf', 'application/pdf', 64, 'pending', 'lecture'
                    )
                    """
                ),
                {"did": doc_id, "uid": user_id, "cid_a": course_a_id},
            )

        # 1. All write methods must fail without lock or when holding lock for a DIFFERENT course
        async with AsyncSession(engine, expire_on_commit=False) as session_g:
            async with session_g.begin():
                repo_g = ChapterRepository(session_g)
                await repo_g.acquire_course_lock(course_a_id)
                created = await repo_g.create(
                    course_id=course_a_id,
                    user_id=user_id,
                    chapter_index=1,
                    title="Old Title",
                    source_document_id=doc_id,
                    source_mode="lecture_1to1",
                    origin_mode="lecture_1to1",
                    status="pending",
                )
                chapter_id = created.id

            # Transaction ended -> after_transaction_end cleared lock marker -> next write raises
            async with session_g.begin():
                fresh = await repo_g.get_by_course_and_id(course_a_id, chapter_id, user_id)
                assert fresh is not None
                with pytest.raises(ChapterLockRequiredError):
                    await repo_g.update(fresh, title="Should Fail Unlocked")
                with pytest.raises(ChapterLockRequiredError):
                    await repo_g.create(
                        course_id=course_a_id,
                        user_id=user_id,
                        chapter_index=2,
                        title="Should Fail",
                    )
                with pytest.raises(ChapterLockRequiredError):
                    await repo_g.delete(fresh)
                with pytest.raises(ChapterLockRequiredError):
                    await repo_g.delete_by_source_document(doc_id, user_id, course_id=course_a_id)

                # Locking wrong course B must still reject mutation on course A
                await repo_g.acquire_course_lock(course_b_id)
                with pytest.raises(ChapterLockRequiredError):
                    await repo_g.upsert_chapter(
                        course_id=course_a_id,
                        user_id=user_id,
                        chapter_index=2,
                        title="Wrong Course Lock",
                    )

        # 2. Stale pre-lock ORM object in same session is invalidated by expire_all() inside acquire_course_lock()
        async with AsyncSession(engine, expire_on_commit=False) as session_a:
            async with session_a.begin():
                repo_a = ChapterRepository(session_a)
                stale_ch = await repo_a.get_by_course_and_id(course_a_id, chapter_id, user_id)
                assert stale_ch is not None
                assert stale_ch.title == "Old Title"

                async with AsyncSession(engine, expire_on_commit=False) as session_b:
                    async with session_b.begin():
                        repo_b = ChapterRepository(session_b)
                        await repo_b.acquire_course_lock(course_a_id)
                        ch_b = await repo_b.get_by_course_and_id(course_a_id, chapter_id, user_id)
                        assert ch_b is not None
                        await repo_b.update(ch_b, title="Updated By Session B")

                await repo_a.acquire_course_lock(course_a_id)
                reloaded = await repo_a.get_by_course_and_id(course_a_id, chapter_id, user_id)
                assert reloaded is not None
                assert reloaded.title == "Updated By Session B"

        # 3. Production fallback: logs warning instead of raising when not in test/dev/debug
        monkeypatch.setattr(chapter_repo_module.settings, "app_env", "production")
        monkeypatch.setattr(chapter_repo_module.settings, "debug", False)
        monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)

        async with AsyncSession(engine, expire_on_commit=False) as session_prod:
            async with session_prod.begin():
                repo_prod = ChapterRepository(session_prod)
                with caplog.at_level(logging.WARNING, logger="edusense.repositories.chapter"):
                    prod_ch = await repo_prod.upsert_chapter(
                        course_id=course_a_id,
                        user_id=user_id,
                        chapter_index=2,
                        title="Prod Warning Only",
                        status="pending",
                    )
        assert prod_ch.title == "Prod Warning Only"
        assert any("acquire_course_lock" in rec.message for rec in caplog.records)
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": user_id})
        await engine.dispose()


@pytest.mark.asyncio
async def test_summarize_chapter_rejects_fresh_generating_and_recovers_stale_generating(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fresh generating chapter raises ChapterAlreadyGeneratingError (409); stale (>5m) recovers."""
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    chapter_id = uuid.uuid4()
    doc_id = uuid.uuid4()

    course = SimpleNamespace(id=course_id, user_id=user_id, name="Test Course")
    fresh_gen_chapter = _make_chapter_obj(
        course_id=course_id,
        user_id=user_id,
        chapter_id=chapter_id,
        source_document_id=doc_id,
        status="generating",
    )
    fresh_gen_chapter.generating_started_at = datetime.now(UTC) - timedelta(seconds=30)

    chunks = [SimpleNamespace(id=uuid.uuid4(), chunk_index=0, page_number=1, content="Chunk text.")]
    course_repo = MagicMock()
    course_repo.get_by_id_and_user = AsyncMock(return_value=course)
    chunk_repo = MagicMock()
    chunk_repo.get_text_chunks_by_document = AsyncMock(return_value=chunks)
    chapter_repo = MagicMock()
    chapter_repo.session = None
    chapter_repo.acquire_course_lock = AsyncMock()
    chapter_repo.get_by_course_and_id = AsyncMock(return_value=fresh_gen_chapter)
    chapter_repo.list_by_source_document = AsyncMock(return_value=[fresh_gen_chapter])

    async def _update(ch: Any, **updates: Any) -> Any:
        for k, v in updates.items():
            setattr(ch, k, v)
        return ch

    chapter_repo.update = AsyncMock(side_effect=_update)
    svc = ChapterService(course_repo=course_repo, chapter_repo=chapter_repo, chunk_repo=chunk_repo)
    monkeypatch.setattr(svc, "_sync_course_summary_chapters", AsyncMock())

    with pytest.raises(ChapterAlreadyGeneratingError):
        await svc.summarize_chapter(user_id=user_id, course_id=course_id, chapter_id=chapter_id)

    # Now mark generating_started_at older than CHAPTER_GENERATING_STALE_SECONDS -> must recover
    fresh_gen_chapter.generating_started_at = datetime.now(UTC) - timedelta(
        seconds=CHAPTER_GENERATING_STALE_SECONDS + 30
    )

    async def _fake_llm(**kwargs: Any) -> tuple[GeneratedChapterContent, str, float, str]:
        del kwargs
        return (
            GeneratedChapterContent(
                title="Recovered Chapter",
                short_description="Short",
                detailed_summary="Detailed recovered summary.",
                key_topics=["Topic"],
                key_concepts=[],
            ),
            "ready",
            0.9,
            "high",
        )

    monkeypatch.setattr(svc, "_generate_chapter_summary", _fake_llm)
    dto = await svc.summarize_chapter(user_id=user_id, course_id=course_id, chapter_id=chapter_id)
    assert dto.status == "ready"
    assert fresh_gen_chapter.generating_started_at is None


@pytest.mark.asyncio
async def test_summarize_chapter_and_auto_map_handle_post_llm_deleted_chapters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Both summarize_chapter and auto_map_clos_to_chapters skip chapters removed during LLM."""
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    ch1_id = uuid.uuid4()
    ch2_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    clo_id = uuid.uuid4()

    # 1. summarize_chapter: chapter vanishes between commit and final re-fetch
    course = SimpleNamespace(id=course_id, user_id=user_id, name="Test Course")
    ch1 = _make_chapter_obj(
        course_id=course_id,
        user_id=user_id,
        chapter_id=ch1_id,
        source_document_id=doc_id,
        status="pending",
    )
    ch1.generating_started_at = None

    course_repo = MagicMock()
    course_repo.get_by_id_and_user = AsyncMock(return_value=course)
    chunk_repo = MagicMock()
    chunk_repo.get_text_chunks_by_document = AsyncMock(
        return_value=[SimpleNamespace(id=uuid.uuid4(), chunk_index=0, page_number=1, content="Content")]
    )
    chapter_repo = MagicMock()
    chapter_repo.session = None
    chapter_repo.acquire_course_lock = AsyncMock()
    chapter_repo.get_by_course_and_id = AsyncMock(side_effect=[ch1, ch1, None])
    chapter_repo.list_by_source_document = AsyncMock(return_value=[ch1])

    async def _update(ch: Any, **updates: Any) -> Any:
        for k, v in updates.items():
            setattr(ch, k, v)
        return ch

    chapter_repo.update = AsyncMock(side_effect=_update)

    svc = ChapterService(course_repo=course_repo, chapter_repo=chapter_repo, chunk_repo=chunk_repo)

    async def _fake_llm(**kwargs: Any) -> tuple[GeneratedChapterContent, str, float, str]:
        del kwargs
        return (
            GeneratedChapterContent(
                title="Snapshot Title",
                short_description="Short",
                detailed_summary="Detailed",
                key_topics=[],
                key_concepts=[],
            ),
            "ready",
            0.9,
            "high",
        )

    monkeypatch.setattr(svc, "_generate_chapter_summary", _fake_llm)
    dto = await svc.summarize_chapter(user_id=user_id, course_id=course_id, chapter_id=ch1_id)
    assert dto.id == ch1_id
    assert dto.status == "ready"
    # update only called once (to set 'generating'), NOT for final deleted chapter
    assert chapter_repo.update.await_count == 1

    # 2. auto_map_clos_to_chapters: ch2 deleted during LLM call -> only ch1 persisted, zero FK error
    clo = SimpleNamespace(id=clo_id, code="CLO1", description="Analyze data structures")
    live_ch1 = _make_chapter_obj(course_id=course_id, user_id=user_id, chapter_id=ch1_id, chapter_index=1)
    live_ch2 = _make_chapter_obj(course_id=course_id, user_id=user_id, chapter_id=ch2_id, chapter_index=2)

    clo_repo = MagicMock()
    clo_repo.list_by_course = AsyncMock(return_value=[clo])
    clo_repo.replace_chapter_clos = AsyncMock(return_value=[clo])

    map_chapter_repo = MagicMock()
    map_chapter_repo.session = None
    map_chapter_repo.acquire_course_lock = AsyncMock()
    map_chapter_repo.list_by_course = AsyncMock(side_effect=[[live_ch1, live_ch2], [live_ch1]])
    map_chapter_repo.update = AsyncMock(side_effect=_update)

    clo_svc = CLOService(
        clo_repo=clo_repo,
        course_repo=course_repo,
        chapter_repo=map_chapter_repo,
    )
    out = await clo_svc.auto_map_clos_to_chapters(course_id=course_id, user_id=user_id)
    assert list(out.keys()) == [str(ch1_id)]
    clo_repo.replace_chapter_clos.assert_awaited_once()
    assert clo_repo.replace_chapter_clos.await_args.kwargs["chapter_id"] == ch1_id


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_postgres_savepoint_preserves_lock_and_extended_table_guards() -> None:
    """Verify begin_nested() commit/rollback preserves lock marker, outer end clears it,
    and CLORepository + DocumentChunkRepository enforce course chapter lock."""
    db_url = _resolve_test_db_url()
    if not db_url:
        if os.environ.get("REQUIRE_POSTGRES_TESTS") == "1":
            pytest.fail("REQUIRE_POSTGRES_TESTS=1 but PostgreSQL test database URL is unavailable")
        pytest.skip("PostgreSQL test database unavailable")

    engine = create_async_engine(db_url, pool_pre_ping=True)
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    clo_id = uuid.uuid4()

    try:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO users (id, email, password_hash, is_active, is_email_verified, current_plan_code) "
                    "VALUES (:uid, :email, 'hash', true, true, 'free')"
                ),
                {"uid": user_id, "email": f"savept_{user_id.hex[:8]}@edusense.test"},
            )
            await conn.execute(
                text("INSERT INTO courses (id, user_id, name, status) VALUES (:cid, :uid, 'Savepoint', 'active')"),
                {"cid": course_id, "uid": user_id},
            )
            await conn.execute(
                text(
                    "INSERT INTO documents (id, user_id, course_id, title, original_file_name, "
                    "storage_object_key, file_type, file_size_bytes, status, document_role) "
                    "VALUES (:did, :uid, :cid, 'Doc', 'doc.pdf', 'docs/s.pdf', "
                    "'application/pdf', 64, 'pending', 'lecture')"
                ),
                {"did": doc_id, "uid": user_id, "cid": course_id},
            )
            await conn.execute(
                text(
                    "INSERT INTO course_clos (id, course_id, user_id, code, description, source) "
                    "VALUES (:cloid, :cid, :uid, 'CLO1', 'Understand locking', 'manual')"
                ),
                {"cloid": clo_id, "cid": course_id, "uid": user_id},
            )

        async with AsyncSession(engine, expire_on_commit=False) as session:
            ch_repo = ChapterRepository(session)
            clo_repo = CLORepository(session)
            chunk_repo = DocumentChunkRepository(session)

            # 1. Extended guards reject CLO & chunk chapter writes without lock
            async with session.begin():
                await ch_repo.acquire_course_lock(course_id)
                ch = await ch_repo.upsert_chapter(
                    course_id=course_id,
                    user_id=user_id,
                    chapter_index=1,
                    title="Ch 1",
                    status="pending",
                )
                ch_id = ch.id

            async with session.begin():
                with pytest.raises(ChapterLockRequiredError):
                    await clo_repo.replace_chapter_clos(
                        chapter_id=ch_id,
                        course_id=course_id,
                        user_id=user_id,
                        clo_ids=[clo_id],
                    )
                with pytest.raises(ChapterLockRequiredError):
                    await clo_repo.replace_chapters_clos_bulk(
                        chapter_to_clo_ids={ch_id: [clo_id]},
                        course_id=course_id,
                        user_id=user_id,
                    )
                with pytest.raises(ChapterLockRequiredError):
                    await chunk_repo.assign_chapter_to_document_chunks(
                        document_id=doc_id,
                        chapter_id=ch_id,
                        course_id=course_id,
                    )

            # 2. Savepoint commit and savepoint rollback MUST NOT clear top-level lock marker
            async with session.begin():
                await ch_repo.acquire_course_lock(course_id)
                async with session.begin_nested():
                    await ch_repo.update(
                        (await ch_repo.get_by_course_and_id(course_id, ch_id, user_id)),  # type: ignore[arg-type]
                        title="Savepoint Committed",
                    )

                try:
                    async with session.begin_nested():
                        raise RuntimeError("rollback nested savepoint")
                except RuntimeError:
                    pass

                # Lock marker must STILL be active for subsequent writes in outer tx
                await clo_repo.replace_chapter_clos(
                    chapter_id=ch_id,
                    course_id=course_id,
                    user_id=user_id,
                    clo_ids=[clo_id],
                )
                await chunk_repo.assign_chapter_to_document_chunks(
                    document_id=doc_id,
                    chapter_id=ch_id,
                    course_id=course_id,
                )

            # Outer tx committed -> lock marker cleared
            async with session.begin():
                with pytest.raises(ChapterLockRequiredError):
                    await ch_repo.upsert_chapter(
                        course_id=course_id,
                        user_id=user_id,
                        chapter_index=2,
                        title="Should Fail After Outer Commit",
                    )
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": user_id})
        await engine.dispose()


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_postgres_cancelled_summarize_restores_status_via_fresh_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """asyncio.CancelledError during LLM must revert status='generating' via fresh AsyncSession."""
    db_url = _resolve_test_db_url()
    if not db_url:
        if os.environ.get("REQUIRE_POSTGRES_TESTS") == "1":
            pytest.fail("REQUIRE_POSTGRES_TESTS=1 but PostgreSQL test database URL is unavailable")
        pytest.skip("PostgreSQL test database unavailable")

    engine = create_async_engine(db_url, pool_pre_ping=True)
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    chapter_id = uuid.uuid4()

    try:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO users (id, email, password_hash, is_active, is_email_verified, current_plan_code) "
                    "VALUES (:uid, :email, 'hash', true, true, 'free')"
                ),
                {"uid": user_id, "email": f"cancel_{user_id.hex[:8]}@edusense.test"},
            )
            await conn.execute(
                text("INSERT INTO courses (id, user_id, name, status) VALUES (:cid, :uid, 'Cancel Course', 'active')"),
                {"cid": course_id, "uid": user_id},
            )
            await conn.execute(
                text(
                    "INSERT INTO documents (id, user_id, course_id, title, original_file_name, "
                    "storage_object_key, file_type, file_size_bytes, status, document_role) "
                    "VALUES (:did, :uid, :cid, 'Cancel Doc', 'c.pdf', 'docs/c.pdf', "
                    "'application/pdf', 64, 'pending', 'lecture')"
                ),
                {"did": doc_id, "uid": user_id, "cid": course_id},
            )
            await conn.execute(
                text(
                    "INSERT INTO document_chunks (id, document_id, chunk_index, content, page_number) "
                    "VALUES (:ckid, :did, 0, 'Noi dung chuong 1', 1)"
                ),
                {"ckid": uuid.uuid4(), "did": doc_id},
            )
            await conn.execute(
                text(
                    "INSERT INTO course_chapters (id, course_id, user_id, source_document_id, "
                    "chapter_index, title, source_mode, origin_mode, status) "
                    "VALUES (:chid, :cid, :uid, :did, 1, 'Ch 1', 'lecture_1to1', 'lecture_1to1', 'pending')"
                ),
                {"chid": chapter_id, "cid": course_id, "uid": user_id, "did": doc_id},
            )

        async with AsyncSession(engine, expire_on_commit=False) as session:
            svc = ChapterService(
                course_repo=CourseRepository(session),
                chapter_repo=ChapterRepository(session),
                chunk_repo=DocumentChunkRepository(session),
            )

            async def _cancelled_llm(**kwargs: Any) -> Any:
                del kwargs
                raise asyncio.CancelledError()

            monkeypatch.setattr(svc, "_generate_chapter_summary", _cancelled_llm)
            with pytest.raises(asyncio.CancelledError):
                await svc.summarize_chapter(
                    user_id=user_id,
                    course_id=course_id,
                    chapter_id=chapter_id,
                )

        # Verify in an independent session that status reverted cleanly & generating_started_at is NULL
        async with engine.begin() as conn:
            row = (
                await conn.execute(
                    text("SELECT status, generating_started_at FROM course_chapters WHERE id = :chid"),
                    {"chid": chapter_id},
                )
            ).one()
            assert row[0] == "pending"
            assert row[1] is None
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": user_id})
        await engine.dispose()

"""Regression tests for OTP dispatch, Celery email/queue tasks, Admin retry, and Vietnamese-only CLOs."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.api.v1.auth import _dispatch_otp_email
from app.clients.queue_client import TaskQueueClient
from app.core.config import settings
from app.services.admin_service import AdminSystemService
from app.services.chapter_service import ChapterService
from app.services.clo_service import CLOService, _ExtractedCLOEntry, _ExtractedCLOResponse, normalize_vietnamese_clos
from app.services.email_service import EmailService, set_email_service
from app.worker.celery_app import celery_app
from app.worker.idempotency import IdempotencyGuard, set_idempotency_guard
from app.worker.tasks.document_tasks import _reembed_missing_key, _stuck_scan_key
from app.worker.tasks.email_tasks import _build_email_dedup_key, send_email_task


def test_dispatch_otp_email_enqueues_without_backend_smtp_credentials() -> None:
    """Backend container intentionally lacks SMTP_* env vars; OTP must still enqueue with unique per-OTP dedup keys."""
    captured: list[dict[str, object]] = []

    class _FakeEmailService:
        def send_email_background(self, **kwargs: object) -> None:
            captured.append(kwargs)

    set_email_service(_FakeEmailService())  # type: ignore[arg-type]
    try:
        with (
            patch.object(settings, "smtp_user", None),
            patch.object(settings, "smtp_password", None),
        ):
            _dispatch_otp_email(
                to_email="student@example.com",
                otp="123456",
                subject="[EduSense] Mã OTP xác thực tài khoản",
                title="Xác thực",
                intro="Đăng ký",
                expire_text="10 phút",
            )
            _dispatch_otp_email(
                to_email="student@example.com",
                otp="654321",
                subject="[EduSense] Mã OTP xác thực tài khoản",
                title="Xác thực",
                intro="Gửi lại",
                expire_text="10 phút",
            )
    finally:
        set_email_service(None)

    assert len(captured) == 2
    assert captured[0]["to_email"] == "student@example.com"
    assert captured[0]["deduplication_key"] != captured[1]["deduplication_key"]


def test_send_email_task_bound_invocation_does_not_raise_type_error() -> None:
    """Calling bound Celery `send_email_task` via `.apply(kwargs=...)` must not collide on `to_email`."""
    fake_guard = MagicMock(spec=IdempotencyGuard)
    fake_guard.acquire.return_value = True
    set_idempotency_guard(fake_guard)
    try:
        with (
            patch.object(settings, "app_env", "development"),
            patch.object(settings, "smtp_host", "smtp.gmail.com"),
            patch.object(settings, "smtp_user", "real-sender@gmail.com"),
            patch.object(settings, "smtp_password", "real-app-password"),
            patch.object(EmailService, "send_email", return_value=True) as mock_send,
        ):
            res = send_email_task.apply(
                kwargs={
                    "to_email": "student@example.com",
                    "subject": "[EduSense] Mã OTP xác thực tài khoản",
                    "body_text": "OTP: 123456",
                    "deduplication_key": "otp:test-123",
                }
            )
            assert res.state == "SUCCESS"
            assert res.result == {"status": "sent", "to_email": "student@example.com"}
            mock_send.assert_called_once()
    finally:
        set_idempotency_guard(None)


def test_send_email_task_skips_placeholder_smtp_credentials() -> None:
    """Placeholder .env.example credentials should skip cleanly with warning instead of retrying."""
    fake_guard = MagicMock(spec=IdempotencyGuard)
    fake_guard.acquire.return_value = True
    set_idempotency_guard(fake_guard)
    try:
        with (
            patch.object(settings, "app_env", "development"),
            patch.object(settings, "smtp_host", "smtp.gmail.com"),
            patch.object(settings, "smtp_user", "your-email@gmail.com"),
            patch.object(settings, "smtp_password", "your-google-app-password"),
            patch.object(EmailService, "send_email") as mock_send,
        ):
            res = send_email_task.apply(
                kwargs={
                    "to_email": "student@example.com",
                    "subject": "OTP",
                    "body_text": "123456",
                }
            )
            assert res.state == "SUCCESS"
            assert res.result["status"] == "skipped"
            mock_send.assert_not_called()
    finally:
        set_idempotency_guard(None)


def test_build_email_dedup_key_handles_bound_self_and_explicit_key() -> None:
    """_build_email_dedup_key safely ignores bound Celery Task `self` in args[0]."""
    dummy_self = object()
    explicit = _build_email_dedup_key(
        dummy_self, to_email="a@b.com", subject="Hi", deduplication_key="otp:abc"
    )
    assert explicit == "otp:abc"
    generated = _build_email_dedup_key(dummy_self, to_email="a@b.com", subject="Hi")
    assert generated.startswith("email:")


def test_queue_client_task_names_are_all_registered_in_celery() -> None:
    """Every TaskQueueClient enqueue_* method must dispatch a task name registered on celery_app."""
    dispatched: list[tuple[str, dict[str, object]]] = []

    def _capture_send_task(name: str, **kwargs: object) -> SimpleNamespace:
        dispatched.append((name, kwargs))
        return SimpleNamespace(id="mock-task-id")

    client = TaskQueueClient()
    with patch.object(celery_app, "send_task", side_effect=_capture_send_task):
        client.enqueue_document_ingestion("doc-1", "user-1")
        client.enqueue_document_summarization("job-1", "user-1", "doc-1")
        client.enqueue_question_bank_generation("job-2", "user-1", {"mode": "document"})
        client.enqueue_practice_grading("att-1", "user-1")
        client.enqueue_study_plan_generation("job-3", "user-1", {"start_date_str": "2026-12-01"})
        client.enqueue_email("a@b.com", "Subject", "Body")
        client.enqueue_reembed_missing_vectors(64)

    for task_name, _ in dispatched:
        assert task_name in celery_app.tasks, f"Task '{task_name}' is not registered in celery_app.tasks"


def test_cronjob_idempotency_keys_include_time_buckets() -> None:
    """Cronjob keys must include time buckets so tasks are not locked out for 24h."""
    assert _stuck_scan_key().count(":") == 2
    assert _reembed_missing_key(64).count(":") == 2


@pytest.mark.asyncio
async def test_admin_retry_job_uses_stored_retry_payload_and_releases_lock() -> None:
    """Admin retry releases idempotency lock and dispatches full kwargs stored in job.result._retry_payload."""
    job_id = uuid.uuid4()
    user_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    failed_job = SimpleNamespace(
        id=job_id,
        user_id=user_id,
        job_type="document_summarization",
        status="failed",
        result={
            "_retry_payload": {
                "document_id": str(doc_id),
                "summary_type": "detailed",
                "plan_code": "pro",
                "summary_scope_mode": "document_outline",
                "chapter_id": None,
                "chapter_ids": None,
            }
        },
    )
    job_repo = MagicMock()
    job_repo.get_job_by_id = AsyncMock(return_value=failed_job)
    job_repo.update_job_status = AsyncMock(return_value=failed_job)

    fake_queue = MagicMock()
    fake_queue.dispatch_task.return_value = "celery-retry-123"
    fake_guard = MagicMock(spec=IdempotencyGuard)

    svc = AdminSystemService(
        document_repo=MagicMock(),
        chunk_repo=MagicMock(),
        job_repo=job_repo,
        user_repo=MagicMock(),
    )
    with (
        patch("app.clients.queue_client.get_queue_client", return_value=fake_queue),
        patch("app.worker.idempotency.get_idempotency_guard", return_value=fake_guard),
    ):
        res = await svc.retry_failed_job(job_id)

    assert res["celery_task_id"] == "celery-retry-123"
    fake_guard.release.assert_called_once_with(str(job_id), task_name="document_summarization")
    fake_queue.dispatch_task.assert_called_once()
    call_kwargs = fake_queue.dispatch_task.call_args.kwargs["kwargs"]
    assert call_kwargs["document_id"] == str(doc_id)
    assert call_kwargs["summary_type"] == "detailed"


def test_normalize_vietnamese_clos_deduplicates_bilingual_entries() -> None:
    """Bilingual (VN + EN) CLOs must collapse to Vietnamese-only entries without English duplicates."""
    raw = [
        {"code": "CLO1", "description": "Understand core algorithms and complexity analysis."},
        {"code": "CLO1", "description": "Hiểu các thuật toán cốt lõi và phân tích độ phức tạp."},
        {"code": "CLO2 (VN)", "description": "Áp dụng cấu trúc dữ liệu vào bài toán thực tế."},
        {"code": "CLO2 (EN)", "description": "Apply data structures to practical problems."},
        {"code": "LO1", "description": "Duplicate English LO1 description."},
        {"code": "CLO3", "description": "Pure English duplicate assigned separate number."},
    ]
    cleaned = normalize_vietnamese_clos(raw)
    assert [item["code"] for item in cleaned] == ["CLO1", "CLO2"]
    assert all("Hiểu" in item["description"] or "Áp dụng" in item["description"] for item in cleaned)


def test_fallback_clo_extractors_keep_vietnamese_only_on_bilingual_syllabus() -> None:
    """Both CLOService and ChapterService regex fallbacks must not duplicate bilingual syllabus lines."""
    bilingual_syllabus = [
        "\n".join(
            [
                "CLO1: Trình bày được kiến trúc phần mềm hiện đại và các mẫu thiết kế.",
                "CLO1: Explain modern software architecture and design patterns.",
                "CLO2: Xây dựng ứng dụng web hoàn chỉnh đáp ứng yêu cầu phi chức năng.",
                "LO2: Build a complete web application meeting non-functional requirements.",
            ]
        )
    ]
    clo_fallback = CLOService._regex_extract_clos(bilingual_syllabus)
    chapter_fallback = ChapterService._fallback_extract_clos(bilingual_syllabus)

    assert [c["code"] for c in clo_fallback] == ["CLO1", "CLO2"]
    assert [c["code"] for c in chapter_fallback] == ["CLO1", "CLO2"]
    assert "Trình bày" in clo_fallback[0]["description"]
    assert "Xây dựng" in chapter_fallback[1]["description"]


@pytest.mark.asyncio
async def test_clo_service_ai_extraction_filters_english_duplicates() -> None:
    """Even if an LLM outputs both Vietnamese and English CLOs, CLOService persists Vietnamese-only."""
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    doc_id = uuid.uuid4()

    course_repo = MagicMock()
    course_repo.get_by_id_and_user = AsyncMock(return_value=SimpleNamespace(id=course_id, name="CS101"))
    course_repo.update = AsyncMock()
    doc_repo = MagicMock()
    doc_repo.list_documents = AsyncMock(return_value=([SimpleNamespace(id=doc_id, document_role="syllabus")], 1))
    chunk_repo = MagicMock()
    chunk_repo.get_text_chunks_by_document = AsyncMock(
        return_value=[SimpleNamespace(content="CLO1: Phân tích hệ thống / Analyze systems")]
    )
    clo_repo = MagicMock()
    clo_repo.upsert_bulk = AsyncMock(return_value=[])
    clo_repo.list_by_course = AsyncMock(return_value=[])

    mock_gemini = MagicMock()
    mock_gemini.model = "gemini-test"
    mock_gemini.agenerate_structured = AsyncMock(
        return_value=_ExtractedCLOResponse(
            clos=[
                _ExtractedCLOEntry(code="CLO1", description="Phân tích và thiết kế hệ thống thông tin."),
                _ExtractedCLOEntry(code="CLO2", description="Analyze and design information systems."),
            ]
        )
    )

    svc = CLOService(
        clo_repo=clo_repo,
        course_repo=course_repo,
        document_repo=doc_repo,
        chunk_repo=chunk_repo,
        gemini_adapter=mock_gemini,
    )
    await svc.extract_clos_from_syllabus(course_id=course_id, user_id=user_id)

    upserted_items = clo_repo.upsert_bulk.call_args.kwargs["items"]
    assert len(upserted_items) == 1
    assert upserted_items[0]["code"] == "CLO1"
    assert "Phân tích" in upserted_items[0]["description"]

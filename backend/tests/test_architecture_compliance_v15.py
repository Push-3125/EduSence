"""End-to-end compliance tests verifying 100% alignment with Architecture Design v1.5.

Covers:
- C4 Level 2/3 Container & Module boundaries (zero app.providers imports in API Backend,
  clean Core & Providers versioned shared packages, Layer 3 peer isolation).
- C4 Level 3/4 AI Service pipeline: Internal API Layer -> QuotaManager (reserve, 80% warning
  flag, refund on failure, fail-closed 503) -> RequestRouter -> RetrievalModule (scoped by
  user_id/document_scope) -> PromptBuilder (untrusted data block) -> GenerationModule +
  two-tier GroundingChecker -> fixed AnswerResult.
- Remote adapters (RemoteLLMAdapter, RemoteEmbeddingAdapter, RemoteJevAdapter) routing 100%
  of API Backend AI operations through AIRequestClient over Internal REST.
- Document indexing embedding_model & embedding_dimension persistence (§5 p.53) + migration 0021.
- Deadline Scanner covering study plan deadlines + deterministic PostgreSQL downgrade idempotency.
- Deployment View invariants (Nginx blocks /internal/, API Backend holds no AI provider keys).
"""

from __future__ import annotations

import pathlib
import sys
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from pydantic import BaseModel

from app.ai_service.main import create_ai_service_app
from app.ai_service.quota_router import (
    InternalRAGAnswerRequest,
    InternalSummarizeRequest,
    QuotaManager,
    RequestRouter,
)
from app.ai_service.rag import GenerationModule, PromptBuilder, RetrievalModule
from app.clients.ai_client import (
    AIRequestClient,
    RemoteEmbeddingAdapter,
    RemoteJevAdapter,
    RemoteLLMAdapter,
)
from app.core import __version__ as core_version
from app.core.ai_types import (
    GeminiResponse,
    JevGradingResult,
    JevRubricCriterionGrade,
    RetrievedChunk,
    RubricSpec,
)
from app.core.config import settings
from app.core.errors import GeminiTimeoutError
from app.providers import __version__ as providers_version
from app.services.document_service import DocumentService
from app.services.quota_service import QuotaExceededError, QuotaServiceUnavailableError, QuotaStatus
from app.services.retrieval_service import RetrievalResult
from app.worker.celery_app import celery_app
from app.worker.idempotency import IdempotencyGuard, set_idempotency_guard
from app.worker.tasks.downgrade_task import _extract_downgrade_scan_key
from app.worker.tasks.reminder_tasks import scan_upcoming_study_plan_reminders

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]


def test_shared_packages_are_versioned_and_pass_strict_ast_boundaries() -> None:
    """Core & Providers are versioned shared packages and pass all R-04 AST boundary checks."""
    assert core_version == "1.5.0"
    assert providers_version == "1.5.0"

    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    from workflow.workflow import check_architecture_boundaries

    violations = check_architecture_boundaries()
    assert violations == [], f"Architecture boundary violations detected: {violations}"


@pytest.mark.asyncio
async def test_c4_level4_rag_pipeline_reserves_quota_emits_warning_and_grounds_answer() -> None:
    """Full Figure 12/13 RAG flow: QuotaManager(80% warning) -> Retrieval -> Prompt -> Grounding."""
    user_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    chunk = RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=doc_id,
        document_title="Algorithms.pdf",
        chunk_index=0,
        page_number=12,
        content="QuickSort has average time complexity O(n log n) using divide and conquer.",
        similarity_score=0.91,
    )

    fake_quota_svc = MagicMock()
    fake_quota_svc.reserve_quota = AsyncMock(
        return_value=QuotaStatus(
            user_id=user_id,
            plan_code="free",
            limit=50,
            used=42,
            remaining=8,
            reset_at=datetime.now(UTC) + timedelta(hours=12),
            is_warning=True,
            can_proceed=True,
            feature="chat",
        )
    )
    fake_quota_svc.refund_quota = AsyncMock()

    fake_retrieval_svc = MagicMock()
    fake_retrieval_svc.retrieve_context = AsyncMock(
        return_value=RetrievalResult(
            chunks=[chunk],
            query="What is QuickSort complexity?",
            total_found=1,
            has_relevant_context=True,
            formatted_context=chunk.content,
        )
    )

    fake_llm = MagicMock()
    fake_llm.agenerate_text = AsyncMock(
        return_value=GeminiResponse(
            text="QuickSort has average time complexity O(n log n) using divide and conquer [1].",
            model="gemini-3.8-flash",
            prompt_tokens=100,
            completion_tokens=25,
            total_tokens=125,
            provider_used="google",
        )
    )

    req_router = RequestRouter(
        quota_manager=QuotaManager(quota_service=fake_quota_svc),
        retrieval_module=RetrievalModule(retrieval_service=fake_retrieval_svc),
        prompt_builder=PromptBuilder(),
        generation_module=GenerationModule(llm_provider=fake_llm),
    )

    result = await req_router.handle_rag_answer(
        InternalRAGAnswerRequest(
            user_id=user_id,
            plan_code="free",
            question="What is QuickSort complexity?",
            document_scope=[doc_id],
            top_k=5,
            enforce_quota=True,
            log_usage=False,
        )
    )

    fake_quota_svc.reserve_quota.assert_awaited_once_with(
        user_id=user_id, plan_code="free", feature="chat"
    )
    fake_quota_svc.refund_quota.assert_not_awaited()
    fake_retrieval_svc.retrieve_context.assert_awaited_once()
    assert fake_retrieval_svc.retrieve_context.call_args.kwargs["document_ids"] == [doc_id]
    assert result["quota_warning"] is True
    assert result["status"] in ("grounded", "low-grounding warning")
    assert result["total_tokens"] == 125
    assert len(result["sources"]) >= 1


@pytest.mark.asyncio
async def test_c4_level4_rag_pipeline_refunds_quota_on_llm_failure_and_fails_closed() -> None:
    """When LLM fails, QuotaManager refunds quota; when Redis fails, fail closed (503)."""
    user_id = uuid.uuid4()
    chunk = RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_title="Notes.pdf",
        chunk_index=0,
        page_number=1,
        content="Database ACID properties guarantee atomicity and durability.",
        similarity_score=0.88,
    )

    fake_quota_svc = MagicMock()
    fake_quota_svc.reserve_quota = AsyncMock(
        return_value=QuotaStatus(
            user_id=user_id,
            plan_code="pro",
            limit=300,
            used=10,
            remaining=290,
            reset_at=datetime.now(UTC) + timedelta(hours=12),
            is_warning=False,
            can_proceed=True,
            feature="chat",
        )
    )
    fake_quota_svc.refund_quota = AsyncMock()

    fake_retrieval_svc = MagicMock()
    fake_retrieval_svc.retrieve_context = AsyncMock(
        return_value=RetrievalResult(
            chunks=[chunk],
            query="Explain ACID",
            total_found=1,
            has_relevant_context=True,
            formatted_context=chunk.content,
        )
    )
    failing_llm = MagicMock()
    failing_llm.agenerate_text = AsyncMock(side_effect=GeminiTimeoutError("Provider timed out"))

    req_router = RequestRouter(
        quota_manager=QuotaManager(quota_service=fake_quota_svc),
        retrieval_module=RetrievalModule(retrieval_service=fake_retrieval_svc),
        prompt_builder=PromptBuilder(),
        generation_module=GenerationModule(llm_provider=failing_llm),
    )

    with pytest.raises(GeminiTimeoutError):
        await req_router.handle_rag_answer(
            InternalRAGAnswerRequest(
                user_id=user_id,
                plan_code="pro",
                question="Explain ACID",
                enforce_quota=True,
                log_usage=False,
            )
        )
    fake_quota_svc.refund_quota.assert_awaited_once_with(user_id=user_id, feature="chat")

    # Fail-closed when Redis down -> QuotaServiceUnavailableError -> HTTP 503
    fake_quota_svc.reserve_quota = AsyncMock(
        side_effect=QuotaServiceUnavailableError("Redis down")
    )
    with pytest.raises(QuotaServiceUnavailableError):
        await req_router.handle_rag_answer(
            InternalRAGAnswerRequest(
                user_id=user_id,
                plan_code="pro",
                question="Explain ACID",
                enforce_quota=True,
                log_usage=False,
            )
        )

    # Exhausted quota -> QuotaExceededError
    fake_quota_svc.reserve_quota = AsyncMock(side_effect=QuotaExceededError("Daily cap reached"))
    with pytest.raises(QuotaExceededError):
        await req_router.handle_rag_answer(
            InternalRAGAnswerRequest(
                user_id=user_id,
                plan_code="free",
                question="Explain ACID",
                enforce_quota=True,
                log_usage=False,
            )
        )


@pytest.mark.asyncio
async def test_remote_adapters_route_api_backend_calls_through_ai_service() -> None:
    """RemoteLLMAdapter, RemoteEmbeddingAdapter, and RemoteJevAdapter talk to AI Service via REST."""

    class _StructuredOut(BaseModel):
        topic: str
        score: int

    ai_app = create_ai_service_app()
    transport = httpx.ASGITransport(app=ai_app)
    client = AIRequestClient(
        base_url="http://ai-service:8001",
        service_token=settings.internal_ai_service_token,
        transport=transport,
    )

    fake_llm = SimpleNamespace(
        model="gemini-3.8-flash",
        agenerate_text=AsyncMock(
            return_value=GeminiResponse(
                text='{"topic": "Graphs", "score": 95}',
                model="gemini-3.8-flash",
                prompt_tokens=12,
                completion_tokens=8,
                total_tokens=20,
                provider_used="google",
            )
        ),
    )
    fake_emb = SimpleNamespace(
        model="intfloat/multilingual-e5-small",
        dimension=3,
        aembed_batch=AsyncMock(return_value=[[0.5, 0.5, 0.707]]),
        aembed_passages=AsyncMock(return_value=[[0.5, 0.5, 0.707]]),
    )
    fake_jev = SimpleNamespace(
        grade_rubric=AsyncMock(
            return_value=JevGradingResult(
                criteria_scores=[
                    JevRubricCriterionGrade(
                        criterion_name="Accuracy",
                        max_points=10.0,
                        awarded_points=9.0,
                        comment="Clear and accurate",
                    )
                ],
                confidence=0.92,
                cited_chunk_ids=[],
            )
        )
    )

    try:
        with (
            patch("app.ai_service.router.get_gemini_adapter", return_value=fake_llm),
            patch("app.ai_service.router.get_embedding_adapter", return_value=fake_emb),
            patch("app.ai_service.quota_router.get_jev_adapter", return_value=fake_jev),
        ):
            llm_remote = RemoteLLMAdapter(ai_client=client)
            structured = await llm_remote.agenerate_structured("Give topic", _StructuredOut)
            assert structured.topic == "Graphs"
            assert structured.score == 95

            emb_remote = RemoteEmbeddingAdapter(ai_client=client)
            vec = await emb_remote.aembed_query("graph search")
            assert len(vec) == 3

            jev_remote = RemoteJevAdapter(ai_client=client)
            grade = await jev_remote.grade_rubric(
                question="Define BFS",
                reference_answer="Level-order traversal",
                contexts=["BFS visits vertices level by level."],
                student_answer="BFS traverses graph level by level.",
                criteria=[RubricSpec(criterion_name="Accuracy", max_points=10.0)],
            )
            assert grade.confidence == 0.92
            assert grade.criteria_scores[0].awarded_points == 9.0
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_ai_service_auto_queues_long_summarization_after_quota_check() -> None:
    """AI Service checks quota and enqueues long summarization to Celery Redis queue (§4.3.3)."""
    user_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    fake_quota_svc = MagicMock()
    fake_quota_svc.reserve_quota = AsyncMock(
        return_value=QuotaStatus(
            user_id=user_id,
            plan_code="pro",
            limit=300,
            used=50,
            remaining=250,
            reset_at=datetime.now(UTC) + timedelta(hours=12),
            is_warning=False,
            can_proceed=True,
            feature="summary",
        )
    )
    fake_queue = MagicMock()
    fake_queue.dispatch_task = MagicMock(return_value="celery-task-sum-1")

    req_router = RequestRouter(quota_manager=QuotaManager(quota_service=fake_quota_svc))
    with patch("app.ai_service.quota_router.get_queue_client", return_value=fake_queue):
        res = await req_router.handle_summarize(
            InternalSummarizeRequest(
                user_id=user_id,
                plan_code="pro",
                prompt="x" * (settings.auto_async_char_threshold + 100),
                document_id=doc_id,
                allow_auto_async=True,
                enforce_quota=True,
            )
        )
    assert res["status"] == "queued"
    assert res["task_id"] == "celery-task-sum-1"
    fake_quota_svc.reserve_quota.assert_awaited_once()
    fake_queue.dispatch_task.assert_called_once()


@pytest.mark.asyncio
async def test_document_ingestion_records_embedding_model_and_dimension() -> None:
    """DocumentService records embedding_model and embedding_dimension when embedded (§5 p.53)."""
    doc_id = uuid.uuid4()
    user_id = uuid.uuid4()
    doc = SimpleNamespace(
        id=doc_id,
        user_id=user_id,
        status="pending",
        storage_object_key="docs/sample.pdf",
        file_type="application/pdf",
        original_file_name="sample.pdf",
        title="Sample",
    )

    doc_repo = MagicMock()
    doc_repo.session = MagicMock()
    doc_repo.get_by_id_and_user = AsyncMock(return_value=doc)
    doc_repo.claim_for_processing = AsyncMock(
        return_value=SimpleNamespace(**{**doc.__dict__, "status": "processing"})
    )
    doc_repo.set_total_chunks = AsyncMock()
    doc_repo.increment_chunks_processed = AsyncMock()
    doc_repo.update = AsyncMock(side_effect=lambda d, **kw: SimpleNamespace(**{**d.__dict__, **kw}))

    chunk_repo = MagicMock()
    chunk_repo.session = MagicMock()
    chunk_repo.upsert_chunks = AsyncMock(return_value=[])
    chunk_repo.delete_chunks_above_index = AsyncMock(return_value=0)
    chunk_repo.count_null_embedding_chunks = AsyncMock(return_value=0)
    storage_client = MagicMock()
    storage_client.download_file = MagicMock(return_value=b"%PDF-1.4 mock")
    extraction_svc = MagicMock()
    extraction_svc.extract = MagicMock(
        return_value=SimpleNamespace(
            full_text="Sample content",
            pages=[SimpleNamespace(page_number=1, text="Sample content")],
            total_pages=1,
            is_scanned_pdf=False,
        )
    )
    chunking_svc = MagicMock()
    chunking_svc.chunk_document = MagicMock(
        return_value=[
            SimpleNamespace(chunk_index=0, content="Sample content", page_number=1, token_count=3)
        ]
    )
    emb_adapter = SimpleNamespace(
        model="intfloat/multilingual-e5-small",
        dimension=384,
        aembed_batch=AsyncMock(return_value=[[0.1] * 384]),
    )

    svc = DocumentService(
        document_repo=doc_repo,
        course_repo=MagicMock(),
        storage_client=storage_client,
        chunk_repo=chunk_repo,
        embedding_adapter=emb_adapter,
        extraction_service=extraction_svc,
        chunking_service=chunking_svc,
    )
    updated = await svc.process_document_ingestion(document_id=doc_id, user_id=user_id)
    assert updated.status == "embedded"
    assert updated.embedding_model == "intfloat/multilingual-e5-small"
    assert updated.embedding_dimension == 384


def test_deadline_scanner_includes_study_plans_and_downgrade_key_is_deterministic() -> None:
    """Celery Beat includes study plan deadlines & downgrade scan key is deterministic hourly."""
    assert "scan-study-plan-deadlines-daily" in celery_app.conf.beat_schedule
    key1 = _extract_downgrade_scan_key()
    key2 = _extract_downgrade_scan_key()
    assert key1 == key2
    assert key1.startswith("downgrade_scan_")

    # Verify scan_upcoming_study_plan_reminders dispatches deduplicated email reminder
    user_id = uuid.uuid4()
    item = SimpleNamespace(
        id=uuid.uuid4(),
        title="Review Chapter 3",
        scheduled_start=datetime.now(UTC) + timedelta(hours=12),
    )
    plan = SimpleNamespace(id=uuid.uuid4(), user_id=user_id, name="Midterm Prep")

    fake_plan_repo = MagicMock()
    fake_plan_repo.list_upcoming_items_between = AsyncMock(
        return_value=[(item, plan, "student@dtu.edu.vn")]
    )
    fake_notif_repo = MagicMock()
    fake_notif_repo.list_existing_dedup_keys = AsyncMock(return_value=set())
    fake_notif_repo.exists_by_dedup_key = AsyncMock(return_value=False)
    fake_notif_repo.create = AsyncMock()
    fake_queue = MagicMock()
    fake_queue.enqueue_email = MagicMock(return_value="email-task-1")

    @asynccontextmanager
    async def _fake_session() -> Any:
        yield AsyncMock()

    store: dict[str, str] = {}

    class _FakeRedis:
        def set(self, k: str, v: Any, ex: int | None = None, nx: bool = False) -> bool:
            if nx and k in store:
                return False
            store[k] = str(v)
            return True

        def get(self, k: str) -> str | None:
            return store.get(k)

        def delete(self, *keys: str) -> int:
            for k in keys:
                store.pop(k, None)
            return len(keys)

    set_idempotency_guard(IdempotencyGuard(redis_client=_FakeRedis()))
    try:
        with (
            patch(
                "app.worker.tasks.reminder_tasks.async_session_factory",
                side_effect=_fake_session,
            ),
            patch(
                "app.worker.tasks.reminder_tasks.StudyPlanRepository",
                return_value=fake_plan_repo,
            ),
            patch(
                "app.worker.tasks.reminder_tasks.NotificationRepository",
                return_value=fake_notif_repo,
            ),
            patch("app.worker.tasks.reminder_tasks.get_queue_client", return_value=fake_queue),
        ):
            res = scan_upcoming_study_plan_reminders(days_ahead=2, run_key="test_sp_scan_1")
        assert res == {"status": "completed", "scanned": 1, "sent": 1, "skipped": 0}
        fake_queue.enqueue_email.assert_called_once()
        fake_notif_repo.create.assert_awaited_once()
    finally:
        set_idempotency_guard(None)


def test_deployment_configs_isolate_ai_service_and_block_internal_proxy() -> None:
    """Nginx blocks /internal/* publicly and docker-compose isolates AI secrets from API Backend."""
    nginx_dev = (REPO_ROOT / "frontend" / "nginx.conf").read_text(encoding="utf-8")
    nginx_tls = (REPO_ROOT / "frontend" / "nginx.tls.conf").read_text(encoding="utf-8")
    assert "proxy_pass $ai_upstream" not in nginx_dev
    assert "proxy_pass $ai_upstream" not in nginx_tls
    assert "return 404;" in nginx_dev
    assert "return 404;" in nginx_tls

    compose_txt = (REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    backend_block = compose_txt.split("  backend:\n")[1].split("  worker:\n")[0]
    assert "GEMINI_API_KEY" not in backend_block
    assert "fastembed_cache" not in backend_block
    assert "target: api-backend" in backend_block

    prod_txt = (REPO_ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8")
    assert "node-frontend" in prod_txt
    assert "node-backend" in prod_txt
    assert "node-data" in prod_txt

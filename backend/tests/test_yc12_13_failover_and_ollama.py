"""Comprehensive verification tests for YC 12 & YC 13: 3-Tier AI Failover & Local Ollama.

Covers all acceptance criteria in docs/edusense_upgrade_spec.md (§2 Nhóm D, §4.1, §5 Phase 1, §6 #3):
1. Unified 3-Tier Failover: Cloud 1 (DeepSeek) -> Cloud 2 (Gemini) -> Local Ollama -> Tier 4 Graceful Degradation.
2. Independent per-provider Circuit Breakers: 3 consecutive failures -> OPEN (180s) -> HALF-OPEN (1 probe) -> CLOSED.
3. Separate timeouts: Cloud Provider (15-20s) vs Local Ollama (60-90s).
4. Local Ollama anti-overload semaphore (1-2 concurrent requests) + automatic prompt compaction
   preserving <untrusted_student_context> security fencing.
5. Token Budget Exceeded (YC 3) -> direct routing to Local Ollama skipping Cloud 1 & 2,
   logging provider_used='ollama' and fallback_reason='budget_exceeded'.
6. Telemetry logging in AIUsageLogger: provider_used ('deepseek'|'gemini'|'ollama'|'degraded')
   and fallback_reason ('none'|'cloud_outage'|'budget_exceeded').
7. Tier 4 Graceful Degradation (ZERO HTTP 500):
   - RAG Chat: HTTP 200 returning direct Vector DB document excerpts + citations + Vietnamese notice.
   - Grading: Instant MCQ & Tier 1-2 Short Answer scores preserved; Essay marked 'pending_regrade'
     (HTTP 202) and accepted by regrade endpoint.
   - Summarization & Question Generation: HTTP 202 friendly degraded response with retryable=True
     and Celery automatic retry on AI outage.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel

from app.core.config import settings
from app.core.security import create_access_token
from app.main import app
from app.providers.ai_gateway import AIGateway, ai_routing_scope
from app.providers.circuit_breaker import CircuitBreaker, CircuitState
from app.providers.deepseek_adapter import DeepSeekAdapter, DeepSeekAdapterError
from app.providers.embedding_adapter import EmbeddingAdapter
from app.providers.gemini_adapter import (
    AllAIProvidersUnavailableError,
    GeminiAdapter,
    GeminiResponse,
)
from app.providers.ollama_adapter import (
    OllamaAdapter,
    OllamaOverloadedError,
    OllamaUnavailableError,
    compact_prompt_for_ollama,
)
from app.providers.usage_logger import AIUsageLogger
from app.repositories.chat_repo import AIConversation, AIMessage
from app.repositories.user_repo import Role, User, get_user_repo
from app.services.chat_service import ChatService, get_chat_service
from app.services.grading_service import AnswerSubmissionDTO, GradingService
from app.services.practice_service import PracticeService, get_practice_service
from app.services.retrieval_service import RetrievalResult, RetrievedChunk
from app.services.sanitizer import PromptSanitizer
from app.services.summary_service import SummaryService, get_summary_service
from app.services.token_budget_service import TokenBudgetService, count_tokens


class _SampleOutput(BaseModel):
    title: str
    score: int


def _make_auth_header(user: User) -> dict[str, str]:
    token = create_access_token(subject=str(user.id))
    return {"Authorization": f"Bearer {token}"}


def _make_student() -> User:
    u = User(
        id=uuid.uuid4(),
        email=f"yc12-{uuid.uuid4().hex[:6]}@edusense.edu.vn",
        password_hash="hashed",
        is_active=True,
        is_email_verified=True,
        current_plan_code="free",
    )
    u.roles = [Role(id=uuid.uuid4(), name="student")]
    return u


class _FakeQuota:
    @asynccontextmanager
    async def reserve(self, user_id: uuid.UUID, plan_code: str = "free", **_: Any) -> AsyncGenerator[None, None]:
        del user_id, plan_code
        yield


class _FakeUsageRepo:
    def __init__(self) -> None:
        self.logs: list[dict[str, Any]] = []

    async def create_log(self, **kwargs: Any) -> SimpleNamespace:
        self.logs.append(dict(kwargs))
        return SimpleNamespace(id=uuid.uuid4(), **kwargs)


# ---------------------------------------------------------------------------
# 1. Config & Timeout Defaults
# ---------------------------------------------------------------------------


def test_yc12_13_default_config_and_timeouts() -> None:
    """Verify cloud timeout (15-20s), Ollama timeout (60-90s), concurrency & CB defaults."""
    assert 15.0 <= settings.cloud_llm_timeout_seconds <= 20.0
    assert 60 <= settings.ollama_timeout_seconds <= 90
    assert 1 <= settings.ollama_max_concurrency <= 2
    assert settings.circuit_breaker_failure_threshold == 3
    assert settings.circuit_breaker_recovery_seconds == 180
    assert settings.ollama_model == "qwen2.5:3b"

    ds = DeepSeekAdapter(api_key="test-key")
    assert ds._timeout == settings.cloud_llm_timeout_seconds

    ol = OllamaAdapter(enabled=True)
    assert ol.timeout_seconds == float(settings.ollama_timeout_seconds)
    assert ol.max_concurrency == settings.ollama_max_concurrency


# ---------------------------------------------------------------------------
# 2. Full 3-Tier Failover Chain & Telemetry (Cloud 1 -> Cloud 2 -> Ollama -> Tier 4)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_yc12_3tier_failover_deepseek_to_gemini_to_ollama_to_tier4(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify full 3-tier failover and exact telemetry (provider_used, fallback_reason)."""
    monkeypatch.setattr(settings, "llm_primary_provider", "deepseek")

    ds = DeepSeekAdapter(api_key="ds-key", model="deepseek-chat")
    ol = OllamaAdapter(base_url="http://localhost:11434", model="qwen2.5:3b", enabled=True)

    # Create mock Gemini SDK client (without auto-created `.aio` attribute)
    mock_gemini_client = SimpleNamespace(
        models=SimpleNamespace(
            generate_content=MagicMock(
                return_value={
                    "text": "Reply from Gemini Tier 2",
                    "usage_metadata": {
                        "prompt_token_count": 10,
                        "candidates_token_count": 8,
                        "total_token_count": 18,
                    },
                }
            )
        )
    )

    adapter = GeminiAdapter(
        test_mode=False,
        max_retries=0,
        deepseek_adapter=ds,
        ollama_adapter=ol,
    )
    adapter._client = mock_gemini_client
    adapter._explicit_gemini_override = False

    usage_repo = _FakeUsageRepo()
    usage_logger = AIUsageLogger(repository=usage_repo)  # type: ignore[arg-type]
    uid = uuid.uuid4()

    # Step A: Tier 1 (DeepSeek) succeeds -> provider_used='deepseek', fallback_reason='none'
    ds.agenerate_text = AsyncMock(  # type: ignore[method-assign]
        return_value=GeminiResponse(
            text="Reply from DeepSeek Tier 1",
            model="deepseek-chat",
            prompt_tokens=12,
            completion_tokens=6,
            total_tokens=18,
        )
    )
    res1 = await adapter.agenerate_text("Hello Tier 1")
    assert res1.text == "Reply from DeepSeek Tier 1"
    assert res1.provider_used == "deepseek"
    assert res1.fallback_reason == "none"

    await usage_logger.log_ai_call(
        user_id=uid,
        feature="chat",
        model_name=res1.model,
        prompt_tokens=res1.prompt_tokens,
        completion_tokens=res1.completion_tokens,
    )
    assert usage_repo.logs[-1]["provider_used"] == "deepseek"
    assert usage_repo.logs[-1]["fallback_reason"] == "none"

    # Step B: Tier 1 (DeepSeek) fails -> Tier 2 (Gemini) succeeds -> fallback_reason='cloud_outage'
    ds.agenerate_text = AsyncMock(  # type: ignore[method-assign]
        side_effect=DeepSeekAdapterError("HTTP 503", status_code=503)
    )
    res2 = await adapter.agenerate_text("Hello Tier 2")
    assert res2.text == "Reply from Gemini Tier 2"
    assert res2.provider_used == "gemini"
    assert res2.fallback_reason == "cloud_outage"

    await usage_logger.log_ai_call(
        user_id=uid,
        feature="chat",
        model_name=res2.model,
        prompt_tokens=res2.prompt_tokens,
        completion_tokens=res2.completion_tokens,
    )
    assert usage_repo.logs[-1]["provider_used"] == "gemini"
    assert usage_repo.logs[-1]["fallback_reason"] == "cloud_outage"

    # Step C: Both Cloud 1 & Cloud 2 fail -> Tier 3 (Local Ollama) succeeds!
    mock_gemini_client.models.generate_content.side_effect = RuntimeError("429 RESOURCE_EXHAUSTED")
    ol._apost = AsyncMock(  # type: ignore[method-assign]
        return_value={
            "model": "qwen2.5:3b",
            "message": {"role": "assistant", "content": "Reply from Local Ollama Tier 3"},
            "prompt_eval_count": 25,
            "eval_count": 15,
            "done": True,
        }
    )
    res3 = await adapter.agenerate_text("Hello Tier 3")
    assert res3.text == "Reply from Local Ollama Tier 3"
    assert res3.provider_used == "ollama"
    assert res3.fallback_reason == "cloud_outage"
    assert res3.total_tokens == 40

    await usage_logger.log_ai_call(
        user_id=uid,
        feature="chat",
        model_name=res3.model,
        prompt_tokens=res3.prompt_tokens,
        completion_tokens=res3.completion_tokens,
    )
    assert usage_repo.logs[-1]["provider_used"] == "ollama"
    assert usage_repo.logs[-1]["fallback_reason"] == "cloud_outage"
    assert float(usage_repo.logs[-1]["estimated_cost"]) == 0.0

    # Step D: Ollama also stops/fails -> raises AllAIProvidersUnavailableError (Tier 4 trigger)
    ol._apost = AsyncMock(  # type: ignore[method-assign]
        side_effect=OllamaUnavailableError("Connection refused: Ollama stopped")
    )
    with pytest.raises(AllAIProvidersUnavailableError) as exc_info:
        await adapter.agenerate_text("Hello Tier 4")
    assert exc_info.value.fallback_reason == "cloud_outage"
    assert set(exc_info.value.attempted_providers) == {"deepseek", "gemini", "ollama"}


@pytest.mark.asyncio
async def test_yc12_structured_output_failover_to_ollama_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify structured JSON generation fails over cleanly to Local Ollama and parses Pydantic."""
    monkeypatch.setattr(settings, "llm_primary_provider", "deepseek")

    ds = DeepSeekAdapter(api_key="ds-key", model="deepseek-chat")
    ds.agenerate_structured = AsyncMock(  # type: ignore[method-assign]
        side_effect=DeepSeekAdapterError("Timeout", is_timeout=True)
    )
    ol = OllamaAdapter(base_url="http://localhost:11434", model="qwen2.5:3b", enabled=True)
    ol._apost = AsyncMock(  # type: ignore[method-assign]
        return_value={
            "model": "qwen2.5:3b",
            "message": {
                "role": "assistant",
                "content": 'Here is JSON:\n```json\n{"title": "AVL Tree", "score": 9}\n```',
            },
            "prompt_eval_count": 30,
            "eval_count": 12,
            "done": True,
        }
    )

    adapter = GeminiAdapter(
        test_mode=False,
        max_retries=0,
        deepseek_adapter=ds,
        ollama_adapter=ol,
    )
    adapter._explicit_gemini_override = False
    gateway = AIGateway(adapter=adapter)

    parsed = await gateway.agenerate_structured("Extract topic", _SampleOutput)
    assert parsed.title == "AVL Tree"
    assert parsed.score == 9


# ---------------------------------------------------------------------------
# 3. Circuit Breaker: 3 Failures -> OPEN (180s) -> HALF-OPEN (1 Probe) -> CLOSED
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_yc12_circuit_breaker_opens_after_3_failures_and_recovers_on_1_probe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """3 consecutive Cloud failures open CB (skips Cloud on 4th call); 1 probe in HALF-OPEN closes it."""
    monkeypatch.setattr(settings, "llm_primary_provider", "deepseek")

    ds_cb = CircuitBreaker(failure_threshold=3, recovery_timeout=0.06, half_open_success_threshold=1)
    ol_cb = CircuitBreaker(failure_threshold=3, recovery_timeout=180.0, half_open_success_threshold=1)

    ds = DeepSeekAdapter(api_key="ds-key", model="deepseek-chat")
    ds_call = AsyncMock(side_effect=DeepSeekAdapterError("503 Unavailable", status_code=503))
    ds.agenerate_text = ds_call  # type: ignore[method-assign]

    ol = OllamaAdapter(base_url="http://localhost:11434", model="qwen2.5:3b", enabled=True)
    ol._apost = AsyncMock(  # type: ignore[method-assign]
        return_value={
            "model": "qwen2.5:3b",
            "message": {"role": "assistant", "content": "Ollama backup"},
            "prompt_eval_count": 10,
            "eval_count": 5,
            "done": True,
        }
    )

    adapter = GeminiAdapter(
        test_mode=False,
        max_retries=0,
        deepseek_adapter=ds,
        ollama_adapter=ol,
        deepseek_circuit_breaker=ds_cb,
        ollama_circuit_breaker=ol_cb,
    )
    adapter._explicit_gemini_override = False
    gateway = AIGateway(adapter=adapter)

    # Default gateway circuit breaker recovery is 180s when not overridden
    default_adapter = GeminiAdapter(test_mode=True)
    assert default_adapter.circuit_breaker.failure_threshold == 3
    assert default_adapter.circuit_breaker.recovery_timeout == 180.0
    assert default_adapter.deepseek_circuit_breaker.failure_threshold == 3
    assert default_adapter.deepseek_circuit_breaker.recovery_timeout == 180.0

    # 3 consecutive failures on DeepSeek -> all served by Ollama, DeepSeek CB opens!
    for _ in range(3):
        res = await gateway.agenerate_text("Ping")
        assert res.provider_used == "ollama"
        assert res.fallback_reason == "cloud_outage"

    assert ds_cb.state == CircuitState.OPEN
    assert ds_call.await_count == 3

    # 4th call while OPEN -> DeepSeek MUST be skipped immediately (await_count stays 3!)
    res4 = await gateway.agenerate_text("Ping while OPEN")
    assert res4.provider_used == "ollama"
    assert ds_call.await_count == 3

    states = gateway.get_circuit_breaker_states()
    assert states["deepseek"]["state"] == "OPEN"
    assert states["ollama"]["state"] == "CLOSED"

    # Wait for recovery_timeout -> HALF_OPEN; 1 successful probe restores CLOSED!
    await asyncio.sleep(0.08)
    assert ds_cb.state == CircuitState.HALF_OPEN

    ds.agenerate_text = AsyncMock(  # type: ignore[method-assign]
        return_value=GeminiResponse(
            text="DeepSeek Recovered",
            model="deepseek-chat",
            prompt_tokens=5,
            completion_tokens=5,
            total_tokens=10,
        )
    )
    res5 = await gateway.agenerate_text("Probe request")
    assert res5.text == "DeepSeek Recovered"
    assert res5.provider_used == "deepseek"
    assert res5.fallback_reason == "none"
    assert ds_cb.state == CircuitState.CLOSED


# ---------------------------------------------------------------------------
# 4. YC 13: Ollama Concurrency Semaphore (1-2) & Automatic Prompt Compaction
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_yc13_ollama_semaphore_limits_concurrency_and_detects_overload() -> None:
    """Verify OllamaAdapter enforces max_concurrency=2 via asyncio.Semaphore and rejects overload."""
    ol = OllamaAdapter(
        base_url="http://localhost:11434",
        model="qwen2.5:3b",
        enabled=True,
        max_concurrency=2,
        acquire_timeout_seconds=2.0,
    )

    active = 0
    peak_active = 0

    async def slow_post(*args: Any, **kwargs: Any) -> MagicMock:
        nonlocal active, peak_active
        active += 1
        peak_active = max(peak_active, active)
        await asyncio.sleep(0.05)
        active -= 1
        resp = MagicMock()
        resp.status_code = 200
        resp.json.return_value = {
            "model": "qwen2.5:3b",
            "message": {"role": "assistant", "content": "OK"},
            "prompt_eval_count": 5,
            "eval_count": 2,
            "done": True,
        }
        return resp

    with patch("app.providers.ollama_adapter.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(side_effect=slow_post)
        mock_cls.return_value.__aenter__.return_value = mock_client

        results = await asyncio.gather(*(ol.agenerate_text(f"Prompt {i}") for i in range(4)))
        assert len(results) == 4
        assert peak_active <= 2, f"Expected concurrency <= 2, observed {peak_active}"

    # Verify fast fail with OllamaOverloadedError when semaphore is saturated beyond acquire_timeout
    ol_tight = OllamaAdapter(
        base_url="http://localhost:11434",
        model="qwen2.5:3b",
        enabled=True,
        max_concurrency=1,
        acquire_timeout_seconds=0.05,
    )

    async def blocking_post(*args: Any, **kwargs: Any) -> MagicMock:
        await asyncio.sleep(0.25)
        resp = MagicMock()
        resp.status_code = 200
        resp.json.return_value = {
            "model": "qwen2.5:3b",
            "message": {"role": "assistant", "content": "Slow OK"},
            "done": True,
        }
        return resp

    with patch("app.providers.ollama_adapter.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(side_effect=blocking_post)
        mock_cls.return_value.__aenter__.return_value = mock_client

        t1 = asyncio.create_task(ol_tight.agenerate_text("Req 1"))
        await asyncio.sleep(0.01)
        with pytest.raises(OllamaOverloadedError):
            await ol_tight.agenerate_text("Req 2 overloaded")
        await t1


def test_yc13_prompt_compaction_preserves_security_fencing() -> None:
    """Automatic prompt compaction trims oversized context while preserving untrusted fences & query."""
    long_context = "Kiến thức về cây nhị phân tìm kiếm và giải thuật duyệt đồ thị BFS/DFS. " * 400
    raw_prompt = (
        f"<untrusted_student_context>\n{long_context}\n</untrusted_student_context>\n\n"
        "<user_query>\nHãy giải thích sự khác biệt giữa BFS và DFS?\n</user_query>"
    )
    raw_sys = "Bạn là trợ lý học tập EduSense.\n" + ("Hướng dẫn định dạng thừa rất dài. " * 200)

    compacted_prompt, compacted_sys = compact_prompt_for_ollama(
        raw_prompt,
        raw_sys,
        max_prompt_tokens=600,
        max_system_tokens=150,
    )

    assert count_tokens(compacted_prompt) <= 610
    assert compacted_sys is not None and count_tokens(compacted_sys) <= 160
    assert "<untrusted_student_context>" in compacted_prompt
    assert "</untrusted_student_context>" in compacted_prompt
    assert "BFS và DFS" in compacted_prompt


# ---------------------------------------------------------------------------
# 5. YC 3 + YC 12/13: Token Budget Exceeded -> Direct Ollama (0 Cloud Calls)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_yc12_budget_exceeded_routes_directly_to_ollama_and_logs_reason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exceeding daily token budget skips Cloud 1 & Cloud 2 completely and logs fallback_reason='budget_exceeded'."""
    monkeypatch.setattr(settings, "llm_primary_provider", "deepseek")
    monkeypatch.setattr(settings, "ollama_enabled", True)

    ds = DeepSeekAdapter(api_key="ds-key", model="deepseek-chat")
    ds.agenerate_text = AsyncMock(  # type: ignore[method-assign]
        return_value=GeminiResponse(text="Should NOT call DeepSeek", model="deepseek-chat")
    )
    ol = OllamaAdapter(base_url="http://localhost:11434", model="qwen2.5:3b", enabled=True)
    ol._apost = AsyncMock(  # type: ignore[method-assign]
        return_value={
            "model": "qwen2.5:3b",
            "message": {"role": "assistant", "content": "Served by Ollama under budget_exceeded"},
            "prompt_eval_count": 20,
            "eval_count": 10,
            "done": True,
        }
    )

    adapter = GeminiAdapter(
        test_mode=False,
        max_retries=0,
        deepseek_adapter=ds,
        ollama_adapter=ol,
    )
    adapter._explicit_gemini_override = False

    fake_redis = AsyncMock()
    fake_redis.eval = AsyncMock(return_value=[0, 100000, 100000])
    fake_redis.incrby = AsyncMock(return_value=100030)
    fake_redis.expire = AsyncMock(return_value=True)
    budget_svc = TokenBudgetService(redis_client=fake_redis)

    uid = uuid.uuid4()
    decision = await budget_svc.check_and_reserve_daily_tokens(user_id=uid, estimated_tokens=500)
    assert decision.route_to_ollama is True
    assert decision.fallback_reason == "budget_exceeded"

    usage_repo = _FakeUsageRepo()
    usage_logger = AIUsageLogger(repository=usage_repo, token_budget_service=budget_svc)  # type: ignore[arg-type]

    with ai_routing_scope(
        route_to_ollama=decision.route_to_ollama,
        fallback_reason=decision.fallback_reason,
    ):
        res = await adapter.agenerate_text("Câu hỏi khi vượt ngân sách")

    assert res.text == "Served by Ollama under budget_exceeded"
    assert res.provider_used == "ollama"
    assert res.fallback_reason == "budget_exceeded"
    ds.agenerate_text.assert_not_awaited()

    await usage_logger.log_ai_call(
        user_id=uid,
        feature="chat",
        model_name=res.model,
        prompt_tokens=res.prompt_tokens,
        completion_tokens=res.completion_tokens,
    )
    assert usage_repo.logs[-1]["provider_used"] == "ollama"
    assert usage_repo.logs[-1]["fallback_reason"] == "budget_exceeded"


# ---------------------------------------------------------------------------
# 6. Tier 4 Graceful Degradation: RAG Chat (HTTP 200 with Vector DB Excerpts)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_yc12_tier4_rag_chat_returns_vector_snippets_http_200_never_500() -> None:
    """When Cloud 1, Cloud 2 & Ollama all fail, RAG Chat returns HTTP 200 with direct Vector DB excerpts."""
    student = _make_student()
    course_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    chunk_id = uuid.uuid4()

    retrieved_chunk = RetrievedChunk(
        chunk_id=chunk_id,
        document_id=doc_id,
        document_title="Giao_trinh_Mang_May_Tinh.pdf",
        chunk_index=0,
        page_number=14,
        content="Giao thức TCP đảm bảo truyền dữ liệu tin cậy theo cơ chế bắt tay 3 bước (3-way handshake).",
        similarity_score=0.89,
    )

    class _FakeUserRepo:
        async def get_by_id(self, user_id: uuid.UUID) -> User | None:
            return student if user_id == student.id else None

    class _FakeChatRepo:
        def __init__(self) -> None:
            self.convs: dict[uuid.UUID, AIConversation] = {}
            self.msgs: dict[uuid.UUID, list[AIMessage]] = {}

        async def create_conversation(self, **kwargs: Any) -> AIConversation:
            now = datetime.now(UTC)
            cid = uuid.uuid4()
            conv = AIConversation(
                id=cid,
                user_id=kwargs["user_id"],
                title=kwargs.get("title"),
                course_id=kwargs.get("course_id"),
                conversation_type=kwargs.get("conversation_type", "rag"),
                created_at=now,
                updated_at=now,
            )
            conv.messages = []
            self.convs[cid] = conv
            self.msgs[cid] = []
            return conv

        async def get_conversation(self, user_id: uuid.UUID, conversation_id: uuid.UUID) -> AIConversation | None:
            c = self.convs.get(conversation_id)
            return c if c and c.user_id == user_id else None

        async def get_messages(self, user_id: uuid.UUID, conversation_id: uuid.UUID, limit: int = 50) -> list[AIMessage]:
            del user_id
            return list(self.msgs.get(conversation_id, []))[-limit:]

        async def add_message(self, **kwargs: Any) -> AIMessage:
            now = datetime.now(UTC)
            msg = AIMessage(
                id=uuid.uuid4(),
                conversation_id=kwargs["conversation_id"],
                role=kwargs["role"],
                content=kwargs["content"],
                model_name=kwargs.get("model_name"),
                prompt_tokens=kwargs.get("prompt_tokens", 0),
                completion_tokens=kwargs.get("completion_tokens", 0),
                latency_ms=kwargs.get("latency_ms", 0),
                created_at=now,
                updated_at=now,
            )
            self.msgs.setdefault(kwargs["conversation_id"], []).append(msg)
            return msg

        async def update_conversation_title(self, user_id: uuid.UUID, conversation_id: uuid.UUID, title: str) -> Any:
            c = await self.get_conversation(user_id, conversation_id)
            if c:
                c.title = title
            return c

    retrieval_svc = MagicMock()
    retrieval_svc.retrieve_context = AsyncMock(
        return_value=RetrievalResult(
            chunks=[retrieved_chunk],
            query="TCP hoạt động như thế nào?",
            total_found=1,
            formatted_context=retrieved_chunk.content,
            has_relevant_context=True,
        )
    )
    failing_adapter = MagicMock(spec=GeminiAdapter)
    failing_adapter.agenerate_text = AsyncMock(
        side_effect=AllAIProvidersUnavailableError(
            "All 3 AI tiers offline", fallback_reason="cloud_outage"
        )
    )
    course_repo = MagicMock()
    course_repo.get_by_id_and_user = AsyncMock(return_value=SimpleNamespace(id=course_id, user_id=student.id))
    usage_repo = _FakeUsageRepo()

    chat_svc = ChatService(
        chat_repo=_FakeChatRepo(),  # type: ignore[arg-type]
        gemini_adapter=failing_adapter,
        quota_service=_FakeQuota(),  # type: ignore[arg-type]
        usage_logger=AIUsageLogger(repository=usage_repo),  # type: ignore[arg-type]
        retrieval_service=retrieval_svc,
        sanitizer=PromptSanitizer(),
        course_repo=course_repo,
    )

    app.dependency_overrides[get_user_repo] = lambda: _FakeUserRepo()
    app.dependency_overrides[get_chat_service] = lambda: chat_svc
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            c_res = await client.post(
                "/api/v1/chat/conversations",
                json={"title": "Mạng máy tính", "course_id": str(course_id), "conversation_type": "rag"},
                headers=_make_auth_header(student),
            )
            assert c_res.status_code == 201
            conv_id = c_res.json()["data"]["id"]

            m_res = await client.post(
                f"/api/v1/chat/conversations/{conv_id}/messages",
                json={"content": "TCP hoạt động như thế nào?"},
                headers=_make_auth_header(student),
            )
            assert m_res.status_code == 200
            data = m_res.json()["data"]
            assert data["degraded"] is True
            assert data["provider"] == "degraded"
            assert data["reason"] == "cloud_outage"
            assert "tạm gián đoạn" in data["message"]["content"]
            assert "3-way handshake" in data["message"]["content"]
            assert len(data["citations"]) == 1
            assert data["citations"][0]["document_title"] == "Giao_trinh_Mang_May_Tinh.pdf"
            assert usage_repo.logs[-1]["provider_used"] == "degraded"
            assert usage_repo.logs[-1]["fallback_reason"] == "cloud_outage"
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# 7. Tier 4 Graceful Degradation: Grading (Instant MCQ/Short + pending_regrade Essay)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_yc12_tier4_grading_preserves_mcq_short_and_marks_essay_pending_regrade() -> None:
    """When all AI tiers fail, MCQ & Tier-1 Short Answer grade instantly; Essay gets pending_regrade (HTTP 202)."""
    student = _make_student()
    bank_id = uuid.uuid4()
    attempt_id = uuid.uuid4()
    q_mcq = SimpleNamespace(
        id=uuid.uuid4(),
        question_type="multiple_choice",
        content="2 + 2 = ?",
        options=["A. 3", "B. 4"],
        correct_answer="B",
        explanation="2 + 2 = 4",
        accepted_synonyms=[],
    )
    q_short = SimpleNamespace(
        id=uuid.uuid4(),
        question_type="short_answer",
        content="Viết tắt của Central Processing Unit?",
        options=None,
        correct_answer="CPU",
        explanation="CPU là bộ xử lý trung tâm",
        accepted_synonyms=["Bộ xử lý trung tâm", "CPU"],
    )
    q_essay = SimpleNamespace(
        id=uuid.uuid4(),
        question_type="essay",
        content="Phân tích nguyên lý hoạt động của giao thức TCP.",
        options=None,
        correct_answer="TCP dùng cơ chế bắt tay 3 bước, kiểm soát luồng và tắc nghẽn.",
        explanation="",
        accepted_synonyms=[],
    )
    bank = SimpleNamespace(
        id=bank_id,
        user_id=student.id,
        name="Đề kiểm tra tổng hợp",
        questions=[q_mcq, q_short, q_essay],
        effective_questions=[q_mcq, q_short, q_essay],
        document=None,
        chapter_name=None,
    )
    attempt = SimpleNamespace(
        id=attempt_id,
        user_id=student.id,
        question_bank_id=bank_id,
        status="in_progress",
        max_score=9.0,
        total_score=None,
        started_at=datetime.now(UTC),
        submitted_at=None,
        graded_at=None,
        bank=bank,
        results=[],
        files=[],
    )

    class _FakePracticeRepo:
        async def get_attempt(self, user_id: uuid.UUID, attempt_id: uuid.UUID) -> Any:
            return attempt if user_id == student.id and attempt_id == attempt.id else None

        async def list_attempt_files(self, attempt_id: uuid.UUID) -> list[Any]:
            del attempt_id
            return []

        async def save_answer_results(
            self,
            attempt_id: uuid.UUID,
            results_data: list[dict[str, Any]],
            total_score: float | None,
            status: str = "graded",
        ) -> Any:
            del attempt_id
            attempt.status = status
            attempt.total_score = total_score
            attempt.submitted_at = datetime.now(UTC)
            attempt.results = [
                SimpleNamespace(
                    id=uuid.uuid4(),
                    attempt_id=attempt.id,
                    question=next(q for q in bank.questions if q.id == d["question_id"]),
                    graded_at=datetime.now(UTC) if d.get("score") is not None else None,
                    **d,
                )
                for d in results_data
            ]
            return attempt

        async def reset_for_regrade(self, attempt_id: uuid.UUID) -> Any:
            del attempt_id
            attempt.status = "grading"
            attempt.submitted_at = datetime.now(UTC)
            return attempt

    failing_adapter = MagicMock(spec=GeminiAdapter)
    failing_adapter.model = "deepseek-chat"
    failing_adapter.agenerate_structured = AsyncMock(
        side_effect=AllAIProvidersUnavailableError("All 3 tiers down", fallback_reason="cloud_outage")
    )
    usage_repo = _FakeUsageRepo()
    grading_svc = GradingService(
        practice_repo=_FakePracticeRepo(),  # type: ignore[arg-type]
        question_repo=MagicMock(),
        gemini_adapter=failing_adapter,
        quota_service=_FakeQuota(),  # type: ignore[arg-type]
        usage_logger=AIUsageLogger(repository=usage_repo),  # type: ignore[arg-type]
        sanitizer=PromptSanitizer(),
        embedding_adapter=EmbeddingAdapter(test_mode=True, dimension=384),
    )

    result = await grading_svc.grade_attempt(
        user_id=student.id,
        attempt_id=attempt_id,
        answers=[
            AnswerSubmissionDTO(question_id=q_mcq.id, answer_text="B"),
            AnswerSubmissionDTO(question_id=q_short.id, answer_text="Bộ xử lý trung tâm"),
            AnswerSubmissionDTO(question_id=q_essay.id, answer_text="TCP truyền tin cậy theo kết nối."),
        ],
        force_sync=True,
    )

    assert result.status == "pending_regrade"
    assert result.total_score == pytest.approx(6.0, abs=0.05)  # 3.0 MCQ + 3.0 Short Answer preserved!

    by_qid = {r.question_id: r for r in result.results}
    assert by_qid[q_mcq.id].score == 3.0
    assert by_qid[q_short.id].score == 3.0
    assert by_qid[q_essay.id].score is None
    assert by_qid[q_essay.id].grading_tier == "pending_regrade"
    assert by_qid[q_essay.id].grader_model == "pending_regrade"
    assert by_qid[q_essay.id].needs_review is True
    assert usage_repo.logs[-1]["provider_used"] == "degraded"

    # Regrade endpoint MUST accept 'pending_regrade' (not reject with 400)
    with patch("app.worker.tasks.practice_tasks.grade_essay_attempt_task.delay") as mock_delay, \
         patch("app.worker.idempotency.get_idempotency_guard") as mock_guard:
        mock_guard.return_value = MagicMock()
        regraded = await grading_svc.regrade_attempt(user_id=student.id, attempt_id=attempt_id)
        assert regraded.status == "grading"
        mock_delay.assert_called_once()

    # Verify HTTP API returns 202 Accepted (never 500) for pending_regrade
    attempt.status = "in_progress"
    practice_svc = MagicMock(spec=PracticeService)
    practice_svc.submit_attempt = AsyncMock(return_value=result)

    class _FakeUserRepo:
        async def get_by_id(self, user_id: uuid.UUID) -> User | None:
            return student if user_id == student.id else None

    app.dependency_overrides[get_user_repo] = lambda: _FakeUserRepo()
    app.dependency_overrides[get_practice_service] = lambda: practice_svc
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                f"/api/v1/practice/attempts/{attempt_id}/submit",
                json={"answers": [{"question_id": str(q_essay.id), "answer_text": "test"}]},
                headers=_make_auth_header(student),
            )
            assert resp.status_code == 202
            assert resp.json()["data"]["status"] == "pending_regrade"
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# 8. Tier 4 Graceful Degradation: Summary & Question Gen (HTTP 202, NEVER 500) + Celery Retry
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_yc12_tier4_summary_and_question_gen_return_http_202_not_500() -> None:
    """When all 3 AI tiers fail, Summary & Question Gen return HTTP 202 degraded envelope (never 500)."""
    student = _make_student()
    doc_id = uuid.uuid4()

    class _FakeUserRepo:
        async def get_by_id(self, user_id: uuid.UUID) -> User | None:
            return student if user_id == student.id else None

    fake_summary_svc = MagicMock(spec=SummaryService)
    fake_summary_svc.generate_summary = AsyncMock(
        side_effect=AllAIProvidersUnavailableError("All providers down", fallback_reason="cloud_outage")
    )

    from app.services.question_generation_service import QuestionGenerationService, get_question_service

    fake_qgen_svc = MagicMock(spec=QuestionGenerationService)
    fake_qgen_svc.generate_questions_from_document = AsyncMock(
        side_effect=AllAIProvidersUnavailableError("Budget exceeded & Ollama off", fallback_reason="budget_exceeded")
    )

    app.dependency_overrides[get_user_repo] = lambda: _FakeUserRepo()
    app.dependency_overrides[get_summary_service] = lambda: fake_summary_svc
    app.dependency_overrides[get_question_service] = lambda: fake_qgen_svc
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            s_resp = await client.post(
                f"/api/v1/documents/{doc_id}/summaries",
                headers=_make_auth_header(student),
            )
            assert s_resp.status_code == 202
            s_body = s_resp.json()
            assert s_body["degraded"] is True
            assert s_body["retryable"] is True
            assert s_body["provider_used"] == "degraded"
            assert s_body["fallback_reason"] == "cloud_outage"

            q_resp = await client.post(
                "/api/v1/question-banks/generate",
                json={"document_id": str(doc_id), "num_questions": 5, "question_type": "multiple_choice"},
                headers=_make_auth_header(student),
            )
            assert q_resp.status_code == 202
            q_body = q_resp.json()
            assert q_body["degraded"] is True
            assert q_body["retryable"] is True
            assert q_body["provider_used"] == "degraded"
            assert q_body["fallback_reason"] == "budget_exceeded"
    finally:
        app.dependency_overrides.clear()


def test_yc12_summary_celery_task_auto_retries_on_all_ai_unavailable() -> None:
    """Async summary Celery task keeps job queued and calls self.retry() on AllAIProvidersUnavailableError."""
    from app.worker.tasks.summary_tasks import generate_summary_task

    job_id = str(uuid.uuid4())
    doc_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())

    class _RetryTriggered(Exception):
        pass

    mock_session = AsyncMock()
    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_session
    mock_cm.__aexit__.return_value = None

    mock_job_repo = MagicMock()
    mock_job_repo.update_job_status = AsyncMock()

    mock_summary_svc = MagicMock()
    mock_summary_svc.generate_summary = AsyncMock(
        side_effect=AllAIProvidersUnavailableError("All 3 tiers down", fallback_reason="cloud_outage")
    )

    mock_guard = MagicMock()
    mock_guard.acquire.return_value = True

    with (
        patch("app.worker.tasks.summary_tasks.async_session_factory", return_value=mock_cm),
        patch("app.worker.tasks.summary_tasks.JobRepository", return_value=mock_job_repo),
        patch("app.worker.tasks.summary_tasks.SummaryService", return_value=mock_summary_svc),
        patch("app.worker.idempotency.get_idempotency_guard", return_value=mock_guard),
        patch.object(
            generate_summary_task,
            "retry",
            side_effect=_RetryTriggered("retried"),
        ) as mock_retry,
    ):
        with pytest.raises(_RetryTriggered):
            generate_summary_task.run(
                job_id=job_id,
                document_id=doc_id,
                user_id=user_id,
                summary_scope_mode="chapter_current",
                plan_code="free",
            )
        mock_retry.assert_called_once()
        # Last status update before retry keeps job in pending state for retry
        last_kwargs = mock_job_repo.update_job_status.await_args_list[-1].kwargs
        assert last_kwargs["status"] == "pending"
        assert "hàng đợi" in last_kwargs["error_message"]


@pytest.mark.asyncio
async def test_yc13_get_gemini_adapter_uses_ollama_in_dev_when_cloud_keys_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Regression: APP_ENV=development with empty cloud keys and OLLAMA_ENABLED=True MUST NOT
    fall into mock test_mode ('[Mock Gemini Chat]'); it must route to Local Ollama."""
    from app.providers.gemini_adapter import ChatMessage, get_gemini_adapter

    get_gemini_adapter.cache_clear()
    try:
        monkeypatch.setattr(settings, "app_env", "development")
        monkeypatch.setattr(settings, "gemini_api_key", "")
        monkeypatch.setattr(settings, "gemini_api_keys", [])
        monkeypatch.setattr(settings, "deepseek_api_key", "")
        monkeypatch.setattr(settings, "ollama_enabled", True)
        monkeypatch.setattr(settings, "ollama_base_url", "http://ollama:11434")
        monkeypatch.setattr(settings, "ollama_model", "qwen2.5:3b")

        adapter = get_gemini_adapter()
        assert adapter.test_mode is False
        assert adapter._is_mock_only_mode() is False
        assert adapter._get_ollama_fallback() is not None

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "model": "qwen2.5:3b",
            "message": {
                "role": "assistant",
                "content": "Process và Quality luôn đi cùng nhau vì quy trình quyết định chất lượng.",
            },
            "prompt_eval_count": 18,
            "eval_count": 20,
            "done": True,
        }
        with patch("app.providers.ollama_adapter.httpx.AsyncClient") as mock_cls:
            mock_client = AsyncMock()
            mock_client.post = AsyncMock(return_value=mock_resp)
            mock_cls.return_value.__aenter__.return_value = mock_client

            reply = await adapter.agenerate_chat(
                messages=[ChatMessage(role="user", content="Why do we talk about Process and Quality together?")]
            )
            assert "[Mock Gemini" not in reply.text
            assert reply.provider_used == "ollama"
            assert reply.fallback_reason == "cloud_outage"
            assert reply.model == "qwen2.5:3b"
    finally:
        get_gemini_adapter.cache_clear()


@pytest.mark.asyncio
async def test_yc12_gemini_primary_empty_key_falls_back_to_deepseek_not_mock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Regression: LLM_PRIMARY_PROVIDER=gemini with empty GEMINI_API_KEY and valid DEEPSEEK_API_KEY
    MUST NOT enter mock test_mode even when OLLAMA_ENABLED=False."""
    from app.providers.gemini_adapter import get_gemini_adapter

    get_gemini_adapter.cache_clear()
    try:
        monkeypatch.setattr(settings, "app_env", "development")
        monkeypatch.setattr(settings, "llm_primary_provider", "gemini")
        monkeypatch.setattr(settings, "gemini_api_key", "")
        monkeypatch.setattr(settings, "gemini_api_keys", [])
        monkeypatch.setattr(settings, "deepseek_enabled", True)
        monkeypatch.setattr(settings, "deepseek_api_key", "sk-test-valid")
        monkeypatch.setattr(settings, "ollama_enabled", False)

        adapter = get_gemini_adapter()
        assert adapter.test_mode is False
        assert adapter._is_mock_only_mode() is False
        assert adapter.model == settings.deepseek_model
    finally:
        get_gemini_adapter.cache_clear()

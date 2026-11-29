"""Focused tests for T-H04: 3-Tier AI Failover, Local Ollama & Single-Probe Circuit Breaker."""

from __future__ import annotations

import asyncio
import time
from unittest.mock import AsyncMock

import pytest

from app.core.errors import AllAIProvidersUnavailableError
from app.providers.circuit_breaker import CircuitBreaker, CircuitBreakerOpenError, CircuitState
from app.providers.gemini_adapter import GeminiAdapter, GeminiResponse
from app.providers.ollama_adapter import (
    OllamaAdapter,
    OllamaOverloadedError,
    compact_prompt_for_ollama,
)


def test_compact_prompt_preserves_untrusted_close_tag_and_user_query() -> None:
    """Audit #24: truncation must never clip </untrusted_student_context> or <user_query>."""
    long_doc = "Nội dung giáo trình dài. " * 600
    prompt = (
        "Hướng dẫn hệ thống.\n"
        f"<untrusted_student_context>\n{long_doc}\n</untrusted_student_context>\n"
        "<user_query>Hãy giải thích ngắn gọn định luật bảo toàn năng lượng?</user_query>"
    )
    compacted, _ = compact_prompt_for_ollama(prompt, max_prompt_tokens=300)
    assert "<untrusted_student_context>" in compacted
    assert "</untrusted_student_context>" in compacted
    assert "<user_query>Hãy giải thích ngắn gọn định luật bảo toàn năng lượng?</user_query>" in compacted


def test_circuit_breaker_half_open_allows_single_probe_only() -> None:
    """Audit #16: 5 concurrent calls in HALF_OPEN allow strictly 1 probe through."""
    cb = CircuitBreaker(failure_threshold=1, recovery_timeout=0.05, half_open_success_threshold=1)
    try:
        cb.call(lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    except RuntimeError:
        pass
    assert cb.state == CircuitState.OPEN
    time.sleep(0.08)

    started = 0

    async def slow_probe() -> str:
        nonlocal started
        started += 1
        await asyncio.sleep(0.08)
        return "recovered"

    async def _run() -> list[str | Exception]:
        tasks = [cb.acall(slow_probe) for _ in range(5)]
        return await asyncio.gather(*tasks, return_exceptions=True)

    results = asyncio.run(_run())
    successes = [r for r in results if r == "recovered"]
    blocked = [r for r in results if isinstance(r, CircuitBreakerOpenError)]
    assert started == 1
    assert len(successes) == 1
    assert len(blocked) == 4
    assert cb.state == CircuitState.CLOSED


def test_circuit_breaker_recovery_timeout_zero_boundary() -> None:
    """Audit #48 (T-L03): elapsed >= recovery_timeout transitions OPEN -> HALF_OPEN at exact boundary."""
    cb = CircuitBreaker(failure_threshold=1, recovery_timeout=0.0, half_open_success_threshold=1)
    try:
        cb.call(lambda: (_ for _ in ()).throw(RuntimeError("trip")))
    except RuntimeError:
        pass
    assert cb.state == CircuitState.HALF_OPEN


def test_three_tier_failover_and_budget_exceeded_routing() -> None:
    """YC 12 & 13: DeepSeek fail -> Gemini fail -> Ollama succeeds; budget_exceeded skips cloud."""

    class FakeDeepSeek:
        is_configured = True
        calls = 0

        async def agenerate_text(self, **_kwargs):
            self.calls += 1
            raise RuntimeError("DeepSeek 503")

    class FakeOllama:
        is_configured = True
        calls = 0
        last_reason = None

        async def agenerate_text(self, *, fallback_reason="cloud_outage", **_kwargs):
            self.calls += 1
            self.last_reason = fallback_reason
            return GeminiResponse(
                text="Trả lời từ Ollama cục bộ",
                model="qwen2.5:3b",
                prompt_tokens=100,
                completion_tokens=40,
                total_tokens=140,
                provider_used="ollama",
                fallback_reason=fallback_reason,
            )

    ds = FakeDeepSeek()
    ol = FakeOllama()
    adapter = GeminiAdapter(
        api_key=None,
        test_mode=False,
        deepseek_adapter=ds,
        ollama_adapter=ol,
    )
    adapter._has_gemini_configured = lambda: False  # type: ignore[method-assign]
    # 1. Cloud fails -> falls back to Tier 3 Ollama
    resp = asyncio.run(adapter.agenerate_text("Giải thích bài 1"))
    assert resp.provider_used == "ollama"
    assert ds.calls == 1
    assert ol.calls == 1

    # 2. budget_exceeded routes directly to Ollama without calling DeepSeek
    resp_budget = asyncio.run(
        adapter.agenerate_text("Giải thích bài 2", route_to_ollama=True, fallback_reason="budget_exceeded")
    )
    assert ds.calls == 1  # untouched!
    assert ol.calls == 2
    assert resp_budget.fallback_reason == "budget_exceeded"

    # 3. All tiers fail -> AllAIProvidersUnavailableError (HTTP 202 handler)
    ol.agenerate_text = AsyncMock(side_effect=RuntimeError("Ollama down"))  # type: ignore[method-assign]
    with pytest.raises(AllAIProvidersUnavailableError):
        asyncio.run(adapter.agenerate_text("Giải thích bài 3"))


def test_ollama_concurrency_cap_fast_fails_overflow() -> None:
    """Audit #3: max_concurrency=2 rejects excess concurrent callers with OllamaOverloadedError."""
    ol = OllamaAdapter(
        base_url="http://localhost:11434",
        model="qwen2.5:3b",
        timeout_seconds=10,
        max_concurrency=2,
        use_redis_semaphore=False,
    )
    in_flight = 0
    peak = 0

    class FakeResp:
        status_code = 200

        def json(self):
            return {"message": {"content": "ok"}, "model": "qwen2.5:3b", "prompt_eval_count": 5, "eval_count": 5}

    class FakeClient:
        async def post(self, *_args, **_kwargs):
            nonlocal in_flight, peak
            in_flight += 1
            peak = max(peak, in_flight)
            await asyncio.sleep(0.25)
            in_flight -= 1
            return FakeResp()

    from unittest.mock import patch

    async def _run():
        with patch("app.providers.ollama_adapter.settings") as ms, patch(
            "app.providers.ollama_adapter.get_shared_http_client", return_value=FakeClient()
        ):
            ms.ollama_enabled = True
            return await asyncio.gather(
                *(ol._apost({"model": "qwen2.5:3b", "messages": []}) for _ in range(6)),
                return_exceptions=True,
            )

    results = asyncio.run(_run())
    overloaded = [r for r in results if isinstance(r, OllamaOverloadedError)]
    succeeded = [r for r in results if isinstance(r, dict)]
    assert peak <= 2
    assert len(succeeded) == 2
    assert len(overloaded) == 4

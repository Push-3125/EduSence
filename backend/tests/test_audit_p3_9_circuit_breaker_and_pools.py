"""Regression tests for P3.9 [M4]: Shared CircuitBreaker (0 DEL on healthy calls, probe TTL), singleton clients."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.clients.ai_client import AIRequestClient, get_notebooklm_client
from app.clients.payment_client import SePayPaymentClient
from app.core.circuit_breaker import CircuitBreaker
from app.providers.jev_adapter import JevAdapter


@pytest.mark.asyncio
async def test_p3_9_circuit_breaker_emits_zero_del_on_100_healthy_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """100 healthy calls in CLOSED state must emit 0 Redis DEL commands; probe TTL >= Ollama timeout."""
    fake_redis = MagicMock()
    fake_redis.get = AsyncMock(return_value=None)
    fake_redis.delete = AsyncMock()
    fake_redis.set = AsyncMock(return_value=True)
    monkeypatch.setattr("app.clients.redis_client.get_redis_client", lambda: fake_redis)

    cb = CircuitBreaker(failure_threshold=3, recovery_timeout=60.0, name="ollama", use_redis=True)
    assert cb.probe_ttl_seconds >= 75 + 15

    async def _ok() -> str:
        return "ok"

    for _ in range(100):
        assert await cb.acall(_ok) == "ok"

    fake_redis.delete.assert_not_awaited()


def test_p3_9_remote_notebooklm_client_is_singleton_preserving_circuit_state() -> None:
    """get_notebooklm_client returns the same instance so open_circuit state persists across requests."""
    ai_client = AIRequestClient(base_url="http://ai:8001", service_token="tok")
    c1 = get_notebooklm_client(ai_client=ai_client)
    c2 = get_notebooklm_client(ai_client=ai_client)
    assert c1 is c2
    c1.open_circuit("rate limit")
    assert c2._circuit_open_until is not None


@pytest.mark.asyncio
async def test_p3_9_jev_and_sepay_reuse_shared_http_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """JevAdapter and SePayPaymentClient must reuse get_shared_http_client() instead of per-request AsyncClient."""
    shared_client = MagicMock()
    jev_resp = MagicMock()
    jev_resp.raise_for_status = MagicMock()
    jev_resp.json = MagicMock(return_value={"choices": [{"message": {"content": '{"ok": true}'}}]})
    shared_client.post = AsyncMock(return_value=jev_resp)

    sepay_resp = MagicMock()
    sepay_resp.status_code = 200
    sepay_resp.json = MagicMock(return_value={"transactions": [{"id": "tx-1"}]})
    shared_client.get = AsyncMock(return_value=sepay_resp)

    monkeypatch.setattr("app.clients.redis_client.get_shared_http_client", lambda: shared_client)

    jev = JevAdapter(api_key="test-jev", enabled=True)
    content = await jev._post_chat_completion([{"role": "user", "content": "hi"}])
    assert content == '{"ok": true}'
    shared_client.post.assert_awaited_once()

    from types import SimpleNamespace

    sepay = SePayPaymentClient(
        app_settings=SimpleNamespace(
            sepay_api_token="tok-123",
            sepay_api_base_url="https://userapi.sepay.vn/v2",
        )  # type: ignore[arg-type]
    )
    rows = await sepay.fetch_transactions(per_page=10, max_pages=1)
    assert len(rows) == 1
    shared_client.get.assert_awaited_once()

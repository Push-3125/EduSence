"""Shared pytest fixtures wiring in-process ASGITransport for AIRequestClient -> AI Service."""

from __future__ import annotations

from collections.abc import Iterator

import httpx
import pytest

from app.ai_service.main import create_ai_service_app
from app.clients.ai_client import AIRequestClient, set_ai_client
from app.core.config import settings


@pytest.fixture(autouse=True)
def _wire_in_process_ai_service_client() -> Iterator[None]:
    """Route API Backend AIRequestClient calls to in-process AI Service ASGI app during tests."""
    ai_app = create_ai_service_app()
    transport = httpx.ASGITransport(app=ai_app)
    client = AIRequestClient(
        base_url="http://ai-service:8001",
        service_token=settings.internal_ai_service_token,
        transport=transport,
    )
    set_ai_client(client)
    yield
    set_ai_client(None)


class _IsolatedAuthRateLimitRedis:
    """Per-test in-memory Redis stub so auth rate limits never bleed across tests."""

    def __init__(self) -> None:
        self._counts: dict[str, int] = {}
        self._ttls: dict[str, int] = {}
        self._values: dict[str, str] = {}

    async def incr(self, key: str) -> int:
        self._counts[key] = self._counts.get(key, 0) + 1
        return self._counts[key]

    async def expire(self, key: str, seconds: int) -> bool:
        self._ttls[key] = seconds
        return True

    async def ttl(self, key: str) -> int:
        return self._ttls.get(key, -1)

    async def pttl(self, key: str) -> int:
        ttl_s = self._ttls.get(key, -1)
        return ttl_s * 1000 if ttl_s > 0 else -1

    async def eval(self, _script: str, _numkeys: int, *args: str) -> list[int]:
        key = args[0]
        window_ms = int(args[1])
        count = self._counts.get(key, 0) + 1
        self._counts[key] = count
        if count == 1 or self._ttls.get(key, -1) < 0:
            self._ttls[key] = max(1, window_ms // 1000)
        return [count, self._ttls[key] * 1000]

    async def get(self, key: str) -> str | None:
        if key in self._values:
            return self._values[key]
        if key in self._counts:
            return str(self._counts[key])
        return None

    async def set(self, key: str, value: str, ex: int | None = None, nx: bool = False) -> bool:
        if nx and key in self._values:
            return False
        self._values[key] = value
        if ex is not None:
            self._ttls[key] = ex
        return True

    async def delete(self, *keys: str) -> int:
        removed = 0
        for key in keys:
            if key in self._values:
                del self._values[key]
                removed += 1
            if key in self._counts:
                del self._counts[key]
                removed += 1
        return removed


@pytest.fixture(autouse=True)
def _isolate_auth_rate_limit_redis(monkeypatch: pytest.MonkeyPatch) -> None:
    """Provide a fresh per-test Redis stub for auth rate limiting and token invalidation."""
    fake_redis = _IsolatedAuthRateLimitRedis()
    monkeypatch.setattr("app.api.v1.auth.get_redis_client", lambda: fake_redis)
    monkeypatch.setattr("app.core.auth_cache.get_redis_client", lambda: fake_redis)
    monkeypatch.setattr("app.services.rate_limit_service.get_redis_client", lambda: fake_redis)

"""Unit and live-Redis tests for RateLimitService (C1)."""

from __future__ import annotations

import os
import socket
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
import redis.asyncio as aioredis

from app.services.rate_limit_service import (
    FIXED_WINDOW_LUA_SCRIPT,
    RateLimitService,
)


class _FakeLuaRedis:
    """In-memory Redis stub emulating FIXED_WINDOW_LUA_SCRIPT atomically."""

    def __init__(self) -> None:
        self.counts: dict[str, int] = {}
        self.pttls: dict[str, int] = {}
        self.eval_calls: int = 0

    async def eval(self, script: str, numkeys: int, *args: str) -> list[int]:
        assert script == FIXED_WINDOW_LUA_SCRIPT
        assert numkeys == 1
        self.eval_calls += 1
        key = args[0]
        window_ms = int(args[1])
        count = self.counts.get(key, 0) + 1
        self.counts[key] = count
        pttl = self.pttls.get(key, -1)
        if count == 1 or pttl < 0:
            self.pttls[key] = window_ms
            pttl = window_ms
        return [count, pttl]

    async def get(self, key: str) -> str | None:
        val = self.counts.get(key)
        return str(val) if val is not None else None

    async def pttl(self, key: str) -> int:
        return self.pttls.get(key, -2)


@pytest.mark.asyncio
async def test_fixed_window_key_format_and_counts() -> None:
    fake = _FakeLuaRedis()
    svc = RateLimitService(redis=fake)

    res1 = await svc.check_and_increment(policy="general", subject="user-1", limit=2, window_seconds=60, now=1200.0)
    assert res1.key == "edusense:rl:general:user-1:20"
    assert res1.allowed is True
    assert res1.count == 1
    assert res1.remaining == 1
    assert res1.reset_ms == 60000
    assert fake.eval_calls == 1

    res2 = await svc.check_and_increment(policy="general", subject="user-1", limit=2, window_seconds=60, now=1210.0)
    assert res2.allowed is True
    assert res2.count == 2
    assert res2.remaining == 0

    res3 = await svc.check_and_increment(policy="general", subject="user-1", limit=2, window_seconds=60, now=1220.0)
    assert res3.allowed is False
    assert res3.count == 3
    assert res3.remaining == 0
    assert res3.retry_after == 60


@pytest.mark.asyncio
async def test_redis_error_fails_open_with_warning(caplog: pytest.LogCaptureFixture) -> None:
    broken = MagicMock()
    broken.eval = AsyncMock(side_effect=ConnectionError("redis down"))
    svc = RateLimitService(redis=broken)

    with caplog.at_level("WARNING"):
        res = await svc.check_and_increment(policy="general", subject="user-2", limit=10)

    assert res.allowed is True
    assert res.degraded is True
    assert res.remaining == 10
    assert any("fail-open" in rec.message for rec in caplog.records)


@pytest.mark.asyncio
async def test_live_redis_lua_script_always_sets_ttl() -> None:
    """When local/CI Redis is reachable, verify real Lua script sets PTTL atomically."""
    redis_url = os.environ.get("TEST_REDIS_URL") or os.environ.get("REDIS_URL") or "redis://localhost:6379/0"
    try:
        host = redis_url.split("@")[-1].split("//")[-1].split(":")[0].split("/")[0]
        socket.gethostbyname(host)
        client = aioredis.from_url(redis_url, decode_responses=True, socket_connect_timeout=1)
        await client.ping()
    except Exception:
        pytest.skip("Redis not reachable for live Lua verification")

    subject = f"test_{uuid.uuid4().hex[:8]}"
    svc = RateLimitService(redis=client)
    try:
        r1 = await svc.check_and_increment(policy="c1test", subject=subject, limit=2, window_seconds=60)
        r2 = await svc.check_and_increment(policy="c1test", subject=subject, limit=2, window_seconds=60)
        r3 = await svc.check_and_increment(policy="c1test", subject=subject, limit=2, window_seconds=60)

        assert r1.allowed is True and r1.count == 1
        assert r2.allowed is True and r2.count == 2
        assert r3.allowed is False and r3.count == 3

        pttl = await client.pttl(r1.key)
        assert 0 < pttl <= 60000

        # Self-healing test: persist key (remove TTL) and confirm next Lua hit restores TTL
        await client.persist(r1.key)
        assert await client.pttl(r1.key) == -1
        await svc.check_and_increment(policy="c1test", subject=subject, limit=2, window_seconds=60)
        healed_pttl = await client.pttl(r1.key)
        assert 0 < healed_pttl <= 60000
    finally:
        await client.delete(r1.key)
        await client.aclose()


@pytest.mark.asyncio
async def test_c2_auth_rate_limit_helpers_always_set_ttl_atomically() -> None:
    """Verify auth.py helpers use atomic Lua via RateLimitService so keys always have TTL."""
    from unittest.mock import patch

    from app.api.v1.auth import (
        _check_redis_rate_limit,
        _is_redis_rate_limited,
        _record_redis_rate_limit_hit,
    )

    fake = _FakeLuaRedis()
    with patch("app.api.v1.auth.get_redis_client", return_value=fake):
        # 1. check_and_increment path (register / reset / otp)
        reg_kwargs = {"scope": "register_email", "identifier": "a@b.vn", "limit": 2, "window_seconds": 3600}
        assert await _check_redis_rate_limit(**reg_kwargs) is None
        assert await _check_redis_rate_limit(**reg_kwargs) is None
        resp_429 = await _check_redis_rate_limit(**reg_kwargs)
        assert resp_429 is not None and resp_429.status_code == 429
        assert all(ttl > 0 for ttl in fake.pttls.values())

        # 2. failed-only login path (record_hit + check_only)
        login_kwargs = {"scope": "login_email", "identifier": "u@b.vn", "limit": 2, "window_seconds": 900}
        assert await _is_redis_rate_limited(**login_kwargs) is None
        await _record_redis_rate_limit_hit(scope="login_email", identifier="u@b.vn", window_seconds=900)
        assert await _is_redis_rate_limited(**login_kwargs) is None
        await _record_redis_rate_limit_hit(scope="login_email", identifier="u@b.vn", window_seconds=900)
        login_429 = await _is_redis_rate_limited(**login_kwargs)
        assert login_429 is not None and login_429.status_code == 429
        assert fake.eval_calls == 5
        assert all(ttl > 0 for ttl in fake.pttls.values())

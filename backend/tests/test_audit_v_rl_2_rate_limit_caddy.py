"""Regression tests for A4 / V-RL-2: Caddy trusted proxy IP resolution and NAT-safe rate limiting."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.requests import Request

from app.api.v1 import auth as auth_api
from app.core.config import settings
from app.core.security import get_client_ip
from app.main import app
from app.services.auth_service import InvalidCredentialsError, get_auth_service


class _FakeRedis:
    def __init__(self) -> None:
        self.counts: dict[str, int] = {}
        self.ttls: dict[str, int] = {}

    async def get(self, key: str) -> str | None:
        val = self.counts.get(key)
        return str(val) if val is not None else None

    async def incr(self, key: str) -> int:
        self.counts[key] = self.counts.get(key, 0) + 1
        return self.counts[key]

    async def expire(self, key: str, seconds: int) -> bool:
        self.ttls[key] = seconds
        return True

    async def ttl(self, key: str) -> int:
        return self.ttls.get(key, 60)


def _make_request(peer_ip: str, xff: str | None = None) -> Request:
    headers = []
    if xff is not None:
        headers.append((b"x-forwarded-for", xff.encode("ascii")))
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/auth/login",
        "headers": headers,
        "client": (peer_ip, 12345),
    }
    return Request(scope)


def test_v_rl_2_trusted_proxy_uses_xff_untrusted_ignores_spoofed_xff(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Trusted proxy (Caddy 172.18.0.2) resolves XFF=203.0.113.7; untrusted peer cannot spoof XFF."""
    monkeypatch.setattr(settings, "forwarded_allow_ips", "127.0.0.1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16")

    trusted_req = _make_request(peer_ip="172.18.0.2", xff="203.0.113.7")
    assert get_client_ip(trusted_req) == "203.0.113.7"

    spoofed_req = _make_request(peer_ip="198.51.100.9", xff="203.0.113.7")
    assert get_client_ip(spoofed_req) == "198.51.100.9"

    # Multi-hop XFF from trusted Caddy: spoofed leftmost IP is ignored via rightmost-untrusted
    multi_hop_req = _make_request(peer_ip="172.18.0.2", xff="1.2.3.4, 203.0.113.7")
    assert get_client_ip(multi_hop_req) == "203.0.113.7"


@pytest.mark.asyncio
async def test_v_rl_2_login_counts_only_failures_and_respects_ip_threshold(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Classroom NAT: unlimited successful logins pass, but exceeding failed-login IP threshold returns 429."""
    fake_redis = _FakeRedis()
    monkeypatch.setattr(auth_api, "get_redis_client", lambda: fake_redis)
    monkeypatch.setattr(settings, "auth_login_max_failures_per_ip", 3)
    monkeypatch.setattr(settings, "auth_login_window_seconds", 900)
    monkeypatch.setattr(settings, "forwarded_allow_ips", "127.0.0.1,172.16.0.0/12")

    now = datetime.now(UTC)
    fake_user = SimpleNamespace(
        id=uuid.uuid4(),
        email="student@edusense.vn",
        full_name="Student",
        role="student",
        current_plan_code="free",
        is_active=True,
        is_email_verified=True,
        created_at=now,
        display_name="Student",
        avatar_url=None,
    )
    fake_tokens = SimpleNamespace(
        access_token="tok-a",
        refresh_token="tok-r",
        token_type="bearer",
        user=fake_user,
    )

    mock_auth = MagicMock()
    mock_auth.login_user = AsyncMock(return_value=fake_tokens)
    app.dependency_overrides[get_auth_service] = lambda: mock_auth
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # 10 successful logins from the same classroom NAT IP must NEVER hit 429
            for i in range(10):
                resp = await client.post(
                    "/api/v1/auth/login",
                    headers={"X-Forwarded-For": "203.0.113.7"},
                    json={"email": f"s{i}@edusense.vn", "password": "ValidPassword123!"},
                )
                assert resp.status_code == 200

            assert fake_redis.counts == {}

            # Now simulate 3 failed logins -> 4th attempt returns 429
            mock_auth.login_user = AsyncMock(side_effect=InvalidCredentialsError("Invalid credentials"))
            for _ in range(3):
                r_fail = await client.post(
                    "/api/v1/auth/login",
                    headers={"X-Forwarded-For": "203.0.113.7"},
                    json={"email": "attacker@edusense.vn", "password": "WrongPassword!"},
                )
                assert r_fail.status_code == 401

            r_blocked = await client.post(
                "/api/v1/auth/login",
                headers={"X-Forwarded-For": "203.0.113.7"},
                json={"email": "other@edusense.vn", "password": "ValidPassword123!"},
            )
            assert r_blocked.status_code == 429
            assert "Retry-After" in r_blocked.headers
    finally:
        app.dependency_overrides.pop(get_auth_service, None)


@pytest.mark.asyncio
async def test_v_rl_2_register_verify_otp_and_redis_fail_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Register/verify-otp enforce configurable limits, and Redis outages fail-open with warning."""
    fake_redis = _FakeRedis()
    monkeypatch.setattr(auth_api, "get_redis_client", lambda: fake_redis)
    monkeypatch.setattr(settings, "auth_register_max_per_ip", 2)
    monkeypatch.setattr(settings, "auth_register_max_per_email", 5)
    monkeypatch.setattr(settings, "auth_verify_otp_max_per_ip", 2)
    monkeypatch.setattr(settings, "auth_verify_otp_max_per_email", 5)

    now = datetime.now(UTC)
    fake_user = SimpleNamespace(
        id=uuid.uuid4(),
        email="u@edusense.vn",
        full_name="Student",
        role="student",
        current_plan_code="free",
        is_active=True,
        is_email_verified=False,
        created_at=now,
        display_name="Student",
        avatar_url=None,
    )
    mock_auth = MagicMock()
    mock_auth.register_user = AsyncMock(return_value=fake_user)
    mock_auth.create_email_verification_otp = AsyncMock(return_value="123456")
    mock_auth.verify_registration_otp = AsyncMock(return_value=fake_user)
    mock_auth.login_user = AsyncMock(
        return_value=SimpleNamespace(
            access_token="tok-a", refresh_token="tok-r", token_type="bearer", user=fake_user
        )
    )
    app.dependency_overrides[get_auth_service] = lambda: mock_auth
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            for i in range(2):
                r = await client.post(
                    "/api/v1/auth/register",
                    headers={"X-Forwarded-For": "203.0.113.88"},
                    json={"email": f"u{i}@edusense.vn", "password": "ValidPassword123!", "full_name": "User"},
                )
                assert r.status_code == 201
            r3 = await client.post(
                "/api/v1/auth/register",
                headers={"X-Forwarded-For": "203.0.113.88"},
                json={"email": "u2@edusense.vn", "password": "ValidPassword123!", "full_name": "User"},
            )
            assert r3.status_code == 429

            for i in range(2):
                rv = await client.post(
                    "/api/v1/auth/verify-otp",
                    headers={"X-Forwarded-For": "203.0.113.89"},
                    json={"email": f"v{i}@edusense.vn", "otp": "123456"},
                )
                assert rv.status_code == 200
            rv3 = await client.post(
                "/api/v1/auth/verify-otp",
                headers={"X-Forwarded-For": "203.0.113.89"},
                json={"email": "v2@edusense.vn", "otp": "123456"},
            )
            assert rv3.status_code == 429

            # Redis outage -> fail-open (login succeeds instead of locking out everyone)
            class _BrokenRedis:
                async def get(self, _k: str):
                    raise ConnectionError("redis down")

                async def incr(self, _k: str):
                    raise ConnectionError("redis down")

            monkeypatch.setattr(auth_api, "get_redis_client", lambda: _BrokenRedis())
            r_login = await client.post(
                "/api/v1/auth/login",
                headers={"X-Forwarded-For": "203.0.113.7"},
                json={"email": "u@edusense.vn", "password": "ValidPassword123!"},
            )
            assert r_login.status_code == 200
    finally:
        app.dependency_overrides.pop(get_auth_service, None)

"""Audit P1.1 [H1] [N7] tests: email-scoped password reset OTP, attempt lockout, and Redis rate limiting."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.v1.auth import router as auth_router
from app.core.security import InvalidTokenError, hash_password
from app.main import app
from app.services.auth_service import AuthService, get_auth_service
from test_auth_password_reset import FakeUserRepository

if not any(getattr(r, "path", "").startswith("/api/v1/auth") for r in app.routes):
    app.include_router(auth_router)


class FakeRedisRateLimiter:
    """Minimal async Redis double supporting INCR, EXPIRE, TTL."""

    def __init__(self) -> None:
        self.counts: dict[str, int] = {}
        self.ttls: dict[str, int] = {}

    async def incr(self, key: str) -> int:
        self.counts[key] = self.counts.get(key, 0) + 1
        return self.counts[key]

    async def expire(self, key: str, seconds: int) -> bool:
        self.ttls[key] = seconds
        return True

    async def ttl(self, key: str) -> int:
        return self.ttls.get(key, 60)


async def _seed_user(repo: FakeUserRepository, email: str) -> Any:
    return await repo.create_user(
        email=email,
        password_hash=hash_password("OldValidPass123!"),
        full_name="Test Student",
        is_email_verified=True,
    )


@pytest.mark.asyncio
async def test_p1_1_otp_scoped_by_email_blocks_cross_user_otp() -> None:
    """User A's OTP must NEVER work when submitted with User B's email."""
    repo = FakeUserRepository()
    user_a = await _seed_user(repo, "alice@edusense.vn")
    user_b = await _seed_user(repo, "bob@edusense.vn")
    svc = AuthService(user_repo=repo)

    ok_a, otp_a = await svc.request_password_reset(user_a.email)
    assert ok_a and otp_a

    # Trying Alice's OTP against Bob's email must fail
    with pytest.raises(InvalidTokenError):
        await svc.reset_password(
            token=otp_a,
            new_password="NewStrongPassword123!",
            email=user_b.email,
        )


@pytest.mark.asyncio
async def test_p1_1_five_wrong_guesses_lock_active_token_even_if_sixth_is_correct() -> None:
    """5 wrong OTP guesses on an email must invalidate the active token permanently."""
    repo = FakeUserRepository()
    user = await _seed_user(repo, "victim@edusense.vn")
    svc = AuthService(user_repo=repo)

    ok, real_otp = await svc.request_password_reset(user.email)
    assert ok and real_otp

    wrong_otp = "000000" if real_otp != "000000" else "999999"
    for _ in range(5):
        with pytest.raises(InvalidTokenError):
            await svc.reset_password(
                token=wrong_otp,
                new_password="NewStrongPassword123!",
                email=user.email,
            )

    # 6th attempt with the REAL OTP must still fail because token was invalidated
    with pytest.raises(InvalidTokenError):
        await svc.reset_password(
            token=real_otp,
            new_password="NewStrongPassword123!",
            email=user.email,
        )


@pytest.mark.asyncio
async def test_p1_1_reset_revokes_existing_refresh_sessions() -> None:
    """Successful password reset must revoke all old refresh tokens."""
    repo = FakeUserRepository()
    user = await _seed_user(repo, "sessions@edusense.vn")
    svc = AuthService(user_repo=repo)

    tokens = await svc.login_user(email=user.email, password="OldValidPass123!")
    ok, otp = await svc.request_password_reset(user.email)
    assert ok and otp

    await svc.reset_password(
        token=otp,
        new_password="BrandNewPassword456!",
        email=user.email,
    )

    from app.services.auth_service import InvalidSessionError

    with pytest.raises(InvalidSessionError):
        await svc.refresh_access_token(tokens.refresh_token)


@pytest.mark.asyncio
async def test_p1_1_endpoint_requires_email_and_enforces_redis_rate_limit() -> None:
    """Confirm endpoint requires email; exceeding Redis rate limit returns 429 + Retry-After."""
    repo = FakeUserRepository()
    user = await _seed_user(repo, "ratelimit@edusense.vn")
    svc = AuthService(user_repo=repo)
    fake_redis = FakeRedisRateLimiter()

    app.dependency_overrides[get_auth_service] = lambda: svc
    try:
        with (
            patch("app.api.v1.auth.get_redis_client", return_value=fake_redis),
            patch("app.api.v1.auth._dispatch_otp_email"),
        ):
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                # Missing email on confirm must fail with 422
                missing_email_res = await client.post(
                    "/api/v1/auth/password-reset/confirm",
                    json={"token": "123456", "new_password": "StrongPassword123!"},
                )
                assert missing_email_res.status_code == 422

                # Request password reset 3 times allowed; 4th triggers 429 + Retry-After
                for i in range(3):
                    res = await client.post(
                        "/api/v1/auth/password-reset/request",
                        json={"email": user.email},
                    )
                    assert res.status_code == 200, f"Attempt {i+1} failed: {res.text}"

                res_429 = await client.post(
                    "/api/v1/auth/password-reset/request",
                    json={"email": user.email},
                )
                assert res_429.status_code == 429
                assert "retry-after" in {k.lower() for k in res_429.headers}
    finally:
        app.dependency_overrides.clear()

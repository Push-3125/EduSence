"""Comprehensive backend tests for RateLimitMiddleware (C3 & C5)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient

from app.ai_service.main import create_ai_service_app
from app.core.security import create_access_token
from app.middleware.rate_limit import RateLimitMiddleware
from app.services.auth_service import UserDTO
from app.services.rate_limit_service import FIXED_WINDOW_LUA_SCRIPT, RateLimitService


class _InMemoryLuaRedis:
    """In-memory Redis stub emulating FIXED_WINDOW_LUA_SCRIPT atomically."""

    def __init__(self) -> None:
        self.counts: dict[str, int] = {}
        self.pttls: dict[str, int] = {}

    async def eval(self, script: str, numkeys: int, *args: str) -> list[int]:
        assert script == FIXED_WINDOW_LUA_SCRIPT
        assert numkeys == 1
        key = args[0]
        window_ms = int(args[1])
        count = self.counts.get(key, 0) + 1
        self.counts[key] = count
        pttl = self.pttls.get(key, -1)
        if count == 1 or pttl < 0:
            self.pttls[key] = window_ms
            pttl = window_ms
        return [count, pttl]


def _make_app(redis_stub: object) -> FastAPI:
    app = FastAPI()
    app.add_middleware(
        RateLimitMiddleware,
        rate_limit_service=RateLimitService(redis=redis_stub),
    )

    @app.get("/health")
    async def health() -> JSONResponse:
        return JSONResponse({"status": "ok"})

    @app.get("/health/ready")
    async def ready() -> JSONResponse:
        return JSONResponse({"status": "ready"})

    @app.post("/api/v1/payments/sepay/webhook")
    async def webhook() -> JSONResponse:
        return JSONResponse({"ok": True})

    @app.get("/api/v1/courses")
    async def courses() -> JSONResponse:
        return JSONResponse({"items": []})

    @app.get("/api/v1/jobs/{job_id}")
    async def job_status(job_id: str) -> JSONResponse:
        return JSONResponse({"id": job_id, "status": "running"})

    @app.get("/api/v1/documents/{doc_id}")
    async def doc_status(doc_id: str) -> JSONResponse:
        return JSONResponse({"id": doc_id, "status": "processing"})

    @app.get("/api/v1/documents")
    async def doc_list() -> JSONResponse:
        return JSONResponse({"items": []})

    @app.get("/api/v1/courses/{course_id}/summary")
    async def course_summary(course_id: str) -> JSONResponse:
        return JSONResponse({"course_id": course_id, "status": "generating"})

    @app.get("/api/v1/practice/attempts/{attempt_id}")
    async def attempt_status(attempt_id: str) -> JSONResponse:
        return JSONResponse({"id": attempt_id, "status": "grading"})

    @app.get("/api/v1/payments/{payment_id}/status")
    async def payment_status(payment_id: str) -> JSONResponse:
        return JSONResponse({"id": payment_id, "status": "pending"})

    @app.post("/api/v1/chat/conversations/{conv_id}/messages")
    async def chat_send(conv_id: str) -> JSONResponse:
        return JSONResponse({"conv_id": conv_id})

    @app.get("/api/v1/question-banks/{bank_id}/export")
    async def export_bank(bank_id: str) -> JSONResponse:
        return JSONResponse({"bank_id": bank_id})

    @app.options("/api/v1/courses")
    async def courses_options() -> JSONResponse:
        return JSONResponse({"ok": True})

    return app


def _make_user_dto(user_id: uuid.UUID, plan_code: str) -> UserDTO:
    return UserDTO(
        id=user_id,
        email=f"{plan_code}@edusense.vn",
        full_name=f"User {plan_code}",
        role="student",
        current_plan_code=plan_code,
        is_active=True,
        is_email_verified=True,
        created_at=datetime.now(UTC),
    )


@pytest.mark.asyncio
async def test_blocks_at_exact_threshold_with_headers_and_logs(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    redis_stub = _InMemoryLuaRedis()
    app = _make_app(redis_stub)
    user_id = uuid.uuid4()
    token = create_access_token(subject=str(user_id))

    monkeypatch.setattr("app.middleware.rate_limit.settings.rate_limit_general_per_min", 3)
    monkeypatch.setattr("app.middleware.rate_limit.settings.rate_limit_enforce", True)

    with (
        patch("app.middleware.rate_limit.get_cached_auth_user", AsyncMock(return_value=None)),
        caplog.at_level("WARNING"),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers = {"Authorization": f"Bearer {token}"}
            for expected_rem in (2, 1, 0):
                res = await client.get("/api/v1/courses", headers=headers)
                assert res.status_code == 200
                assert res.headers["x-ratelimit-limit"] == "3"
                assert res.headers["x-ratelimit-remaining"] == str(expected_rem)
                assert int(res.headers["x-ratelimit-reset"]) > 0

            blocked = await client.get("/api/v1/courses", headers=headers)
            assert blocked.status_code == 429
            assert blocked.headers["x-ratelimit-limit"] == "3"
            assert blocked.headers["x-ratelimit-remaining"] == "0"
            assert int(blocked.headers["retry-after"]) >= 1
            body = blocked.json()
            assert body["success"] is False
            assert body["error"]["code"] == "RATE_LIMIT_EXCEEDED"
            assert body["error"]["details"]["policy"] == "general"

    assert all(pttl > 0 for pttl in redis_stub.pttls.values())
    assert any("rate_limit_blocked" in rec.message for rec in caplog.records)


@pytest.mark.asyncio
async def test_exempt_routes_never_rate_limited(monkeypatch: pytest.MonkeyPatch) -> None:
    redis_stub = _InMemoryLuaRedis()
    app = _make_app(redis_stub)
    user_id = uuid.uuid4()
    token = create_access_token(subject=str(user_id))
    auth_headers = {"Authorization": f"Bearer {token}"}

    monkeypatch.setattr("app.middleware.rate_limit.settings.rate_limit_general_per_min", 1)
    monkeypatch.setattr("app.middleware.rate_limit.settings.rate_limit_anon_ip_per_min", 1)

    exempt_calls = [
        ("OPTIONS", "/api/v1/courses"),
        ("GET", "/health"),
        ("GET", "/health/ready"),
        ("POST", "/api/v1/payments/sepay/webhook"),
        ("GET", f"/api/v1/jobs/{uuid.uuid4()}"),
        ("GET", f"/api/v1/documents/{uuid.uuid4()}"),
        ("GET", f"/api/v1/documents?course_id={uuid.uuid4()}"),
        ("GET", f"/api/v1/courses/{uuid.uuid4()}/summary"),
        ("GET", f"/api/v1/practice/attempts/{uuid.uuid4()}"),
        ("GET", f"/api/v1/payments/{uuid.uuid4()}/status"),
    ]

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for method, path in exempt_calls:
            for _ in range(3):
                res = await client.request(method, path, headers=auth_headers)
                assert res.status_code == 200, f"Exempt {method} {path} returned {res.status_code}"
                assert "x-ratelimit-limit" not in res.headers

    assert redis_stub.counts == {}


@pytest.mark.asyncio
async def test_ai_burst_distinguishes_free_vs_pro_via_auth_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    redis_stub = _InMemoryLuaRedis()
    app = _make_app(redis_stub)
    free_id = uuid.uuid4()
    pro_id = uuid.uuid4()
    free_token = create_access_token(subject=str(free_id))
    pro_token = create_access_token(subject=str(pro_id))

    monkeypatch.setattr("app.middleware.rate_limit.settings.rate_limit_ai_burst_free_per_min", 2)
    monkeypatch.setattr("app.middleware.rate_limit.settings.rate_limit_ai_burst_pro_per_min", 4)
    monkeypatch.setattr("app.middleware.rate_limit.settings.rate_limit_enforce", True)

    async def _fake_cache(uid: uuid.UUID) -> UserDTO | None:
        if uid == pro_id:
            return _make_user_dto(pro_id, "pro")
        return _make_user_dto(free_id, "free")

    conv_path = f"/api/v1/chat/conversations/{uuid.uuid4()}/messages"
    with patch("app.middleware.rate_limit.get_cached_auth_user", side_effect=_fake_cache):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # Free user blocked on 3rd request
            for _ in range(2):
                r = await client.post(conv_path, headers={"Authorization": f"Bearer {free_token}"})
                assert r.status_code == 200
                assert r.headers["x-ratelimit-limit"] == "2"
            r_free_block = await client.post(conv_path, headers={"Authorization": f"Bearer {free_token}"})
            assert r_free_block.status_code == 429

            # Pro user allowed 4 requests, blocked on 5th
            for _ in range(4):
                r = await client.post(conv_path, headers={"Authorization": f"Bearer {pro_token}"})
                assert r.status_code == 200
                assert r.headers["x-ratelimit-limit"] == "4"
            r_pro_block = await client.post(conv_path, headers={"Authorization": f"Bearer {pro_token}"})
            assert r_pro_block.status_code == 429


@pytest.mark.asyncio
async def test_heavy_io_and_anon_ip_policies(monkeypatch: pytest.MonkeyPatch) -> None:
    redis_stub = _InMemoryLuaRedis()
    app = _make_app(redis_stub)
    user_id = uuid.uuid4()
    token = create_access_token(subject=str(user_id))

    monkeypatch.setattr("app.middleware.rate_limit.settings.rate_limit_heavy_io_per_min", 2)
    monkeypatch.setattr("app.middleware.rate_limit.settings.rate_limit_anon_ip_per_min", 2)
    monkeypatch.setattr("app.middleware.rate_limit.settings.rate_limit_enforce", True)

    with patch("app.middleware.rate_limit.get_cached_auth_user", AsyncMock(return_value=None)):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            export_path = f"/api/v1/question-banks/{uuid.uuid4()}/export"
            for _ in range(2):
                r = await client.get(export_path, headers={"Authorization": f"Bearer {token}"})
                assert r.status_code == 200
                assert r.headers["x-ratelimit-limit"] == "2"
            assert (await client.get(export_path, headers={"Authorization": f"Bearer {token}"})).status_code == 429

            # Unauthenticated hits anon_ip bucket
            for _ in range(2):
                r = await client.get("/api/v1/courses")
                assert r.status_code == 200
                assert r.headers["x-ratelimit-limit"] == "2"
            assert (await client.get("/api/v1/courses")).status_code == 429


@pytest.mark.asyncio
async def test_redis_error_fails_open(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    broken_redis = MagicMock()
    broken_redis.eval = AsyncMock(side_effect=ConnectionError("Redis offline"))
    app = _make_app(broken_redis)
    monkeypatch.setattr("app.middleware.rate_limit.settings.rate_limit_enforce", True)

    with caplog.at_level("WARNING"):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            res = await client.get("/api/v1/courses")
            assert res.status_code == 200

    assert any("fail-open" in rec.message for rec in caplog.records)


@pytest.mark.asyncio
async def test_enforce_false_logs_would_block_without_blocking(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    redis_stub = _InMemoryLuaRedis()
    app = _make_app(redis_stub)
    user_id = uuid.uuid4()
    token = create_access_token(subject=str(user_id))

    monkeypatch.setattr("app.middleware.rate_limit.settings.rate_limit_general_per_min", 1)
    monkeypatch.setattr("app.middleware.rate_limit.settings.rate_limit_enforce", False)

    with (
        patch("app.middleware.rate_limit.get_cached_auth_user", AsyncMock(return_value=None)),
        caplog.at_level("WARNING"),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers = {"Authorization": f"Bearer {token}"}
            assert (await client.get("/api/v1/courses", headers=headers)).status_code == 200
            second = await client.get("/api/v1/courses", headers=headers)
            assert second.status_code == 200
            assert second.headers["x-ratelimit-remaining"] == "0"

    assert any("rate_limit_would_block" in rec.message for rec in caplog.records)


def test_ai_service_does_not_attach_rate_limit_middleware() -> None:
    ai_app = create_ai_service_app()
    middleware_classes = [m.cls for m in ai_app.user_middleware]
    assert RateLimitMiddleware not in middleware_classes

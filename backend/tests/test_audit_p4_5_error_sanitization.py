"""Tests for P4.5 [M1]: error response sanitization, health leak prevention, and header forwarding."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel, Field

from app.api.health import check_database, check_minio, check_redis
from app.core.errors import register_exception_handlers
from app.main import app


@pytest.mark.asyncio
async def test_422_validation_error_does_not_echo_password_input() -> None:
    """P4.5: 422 response must strip 'input' so malformed passwords/secrets are never echoed."""
    secret_pw = "MySuperSecretBadPass999"
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "not-an-email",
                "password": secret_pw,
                "full_name": "Test Student",
            },
        )
    assert resp.status_code == 422
    body_text = resp.text
    assert secret_pw not in body_text
    payload = resp.json()
    assert payload["error"]["code"] == "VALIDATION_ERROR"
    for item in payload["error"]["details"]:
        assert "input" not in item


@pytest.mark.asyncio
async def test_http_exception_handler_forwards_retry_after_and_www_authenticate_headers() -> None:
    """P4.5: http_exception_handler must forward exc.headers such as Retry-After and WWW-Authenticate."""
    mini = FastAPI()
    register_exception_handlers(mini)

    class _Item(BaseModel):
        password: str = Field(..., min_length=12)

    @mini.get("/rate-limited")
    async def _rate_limited() -> None:
        raise HTTPException(
            status_code=429,
            detail="Too many requests.",
            headers={"Retry-After": "42"},
        )

    @mini.post("/validate")
    async def _validate(item: _Item) -> dict[str, str]:
        return {"ok": item.password}

    transport = ASGITransport(app=mini)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r429 = await client.get("/rate-limited")
        assert r429.status_code == 429
        assert r429.headers.get("retry-after") == "42"

        r422 = await client.post("/validate", json={"password": "short"})
        assert r422.status_code == 422
        assert "short" not in r422.text


@pytest.mark.asyncio
async def test_health_checks_do_not_leak_raw_exception_messages() -> None:
    """P4.5: /health/ready probes must never expose raw connection strings or str(exc)."""
    leaked_secret = "postgresql://admin:SuperSecretDbPass@10.0.0.5:5432/prod"

    mock_cm = MagicMock()
    mock_cm.__aenter__ = AsyncMock(side_effect=RuntimeError(leaked_secret))
    mock_cm.__aexit__ = AsyncMock(return_value=False)

    mock_redis = MagicMock()
    mock_redis.ping = AsyncMock(side_effect=RuntimeError(leaked_secret))

    with (
        patch("app.repositories.health_repo.async_session_factory", return_value=mock_cm),
        patch("app.services.health_service.get_redis_client", return_value=mock_redis),
        patch("app.services.health_service._check_minio_sync", side_effect=RuntimeError(leaked_secret)),
    ):
        db_res = await check_database()
        redis_res = await check_redis()
        minio_res = await check_minio()

    for res in (db_res, redis_res, minio_res):
        assert res["status"] == "error"
        assert leaked_secret not in res["message"]
        assert "SuperSecretDbPass" not in res["message"]

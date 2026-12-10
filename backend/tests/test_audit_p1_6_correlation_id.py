"""Regression tests for P1.6 [M2]: X-Correlation-ID validation prevents non-ASCII HTTP 500 crashes."""

from __future__ import annotations

import re

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.middleware.correlation import CorrelationIDMiddleware

_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def _make_app() -> FastAPI:
    mini = FastAPI()
    mini.add_middleware(CorrelationIDMiddleware, service_name="test-svc")

    @mini.get("/ping")
    async def ping() -> dict[str, str]:
        return {"ok": "true"}

    return mini


@pytest.mark.asyncio
async def test_p1_6_non_ascii_correlation_id_returns_200_with_fresh_uuid() -> None:
    """Header containing non-ASCII ('é') must NOT crash with 500; replaced by fresh UUID."""
    mini = _make_app()
    raw_scope_headers = [(b"x-correlation-id", "caf\xe9-id".encode("latin-1"))]
    captured_status = None
    captured_headers: dict[bytes, bytes] = {}

    async def receive() -> dict[str, object]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(msg: dict[str, object]) -> None:
        nonlocal captured_status
        if msg["type"] == "http.response.start":
            captured_status = msg["status"]
            for k, v in msg.get("headers", []):  # type: ignore[union-attr]
                captured_headers[k.lower()] = v

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/ping",
        "raw_path": b"/ping",
        "query_string": b"",
        "headers": raw_scope_headers,
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }

    await mini(scope, receive, send)
    assert captured_status == 200
    cid = captured_headers[b"x-correlation-id"].decode("ascii")
    assert _UUID_RE.fullmatch(cid)


@pytest.mark.asyncio
async def test_p1_6_oversized_and_valid_correlation_ids() -> None:
    """Header >64 chars is replaced; valid [A-Za-z0-9._-]{1,64} header is preserved."""
    mini = _make_app()
    transport = ASGITransport(app=mini)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r_long = await client.get("/ping", headers={"X-Correlation-ID": "a" * 1000})
        assert r_long.status_code == 200
        long_cid = r_long.headers["X-Correlation-ID"]
        assert long_cid != "a" * 1000
        assert _UUID_RE.fullmatch(long_cid)

        r_valid = await client.get("/ping", headers={"X-Correlation-ID": "req_2026.01-abc_99"})
        assert r_valid.status_code == 200
        assert r_valid.headers["X-Correlation-ID"] == "req_2026.01-abc_99"

"""Tests for Structured JSON Logging and X-Correlation-ID ASGI middleware propagation."""

from __future__ import annotations

import json
import logging

import httpx
import pytest
from fastapi import FastAPI

from app.core.logging import (
    CORRELATION_ID_HEADER,
    StructuredJSONFormatter,
    get_correlation_id,
    set_correlation_id,
    set_log_user_id,
)
from app.middleware.correlation import CorrelationIDMiddleware


def test_structured_json_formatter_emits_required_fields() -> None:
    """StructuredJSONFormatter includes timestamp, level, service, correlation_id, user_id, latency_ms."""
    cid = set_correlation_id("cid-test-123")
    set_log_user_id("user-456")
    formatter = StructuredJSONFormatter(service_name="edusense-backend")
    record = logging.LogRecord(
        name="edusense.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Processed request",
        args=(),
        exc_info=None,
    )
    record.latency_ms = 42.567
    raw = formatter.format(record)
    parsed = json.loads(raw)

    assert parsed["level"] == "INFO"
    assert parsed["service"] == "edusense-backend"
    assert parsed["correlation_id"] == cid
    assert parsed["user_id"] == "user-456"
    assert parsed["latency_ms"] == 42.57
    assert "timestamp" in parsed


@pytest.mark.asyncio
async def test_correlation_id_middleware_propagates_and_generates_header() -> None:
    """Middleware echoes incoming X-Correlation-ID and generates a UUID4 when absent."""
    test_app = FastAPI()
    test_app.add_middleware(CorrelationIDMiddleware, service_name="edusense-backend")

    @test_app.get("/ping")
    async def ping() -> dict[str, str]:
        return {"cid": get_correlation_id()}

    transport = httpx.ASGITransport(app=test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r1 = await client.get("/ping", headers={CORRELATION_ID_HEADER: "trace-abc-999"})
        assert r1.status_code == 200
        assert r1.headers[CORRELATION_ID_HEADER] == "trace-abc-999"
        assert r1.json()["cid"] == "trace-abc-999"

        r2 = await client.get("/ping")
        assert r2.status_code == 200
        generated = r2.headers[CORRELATION_ID_HEADER]
        assert len(generated) >= 32
        assert r2.json()["cid"] == generated

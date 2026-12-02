"""Integration tests for isolated AI Service internal auth, RequestRouter, and AIRequestClient."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.ai_service.main import create_ai_service_app
from app.clients.ai_client import INTERNAL_SERVICE_TOKEN_HEADER, AIRequestClient, AIServiceClientError
from app.core.config import settings


@pytest.mark.asyncio
async def test_ai_service_rejects_missing_or_invalid_service_token() -> None:
    """Internal endpoints MUST return 401 when token is missing and 403 when token is wrong."""
    ai_app = create_ai_service_app()
    transport = httpx.ASGITransport(app=ai_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://ai-service:8001") as client:
        # Public internal health check works
        health = await client.get("/health")
        assert health.status_code == 200
        assert health.json()["service"] == "edusense-ai"

        # Missing token -> 401
        r_missing = await client.post("/internal/v1/embed", json={"texts": ["hello"]})
        assert r_missing.status_code == 401

        # Wrong token -> 403
        r_wrong = await client.post(
            "/internal/v1/embed",
            json={"texts": ["hello"]},
            headers={INTERNAL_SERVICE_TOKEN_HEADER: "wrong-token"},
        )
        assert r_wrong.status_code == 403


@pytest.mark.asyncio
async def test_ai_client_authenticates_and_calls_internal_endpoints() -> None:
    """AIRequestClient sends X-Internal-Service-Token and parses internal AI responses."""
    ai_app = create_ai_service_app()
    transport = httpx.ASGITransport(app=ai_app)

    fake_adapter = SimpleNamespace(
        model="intfloat/multilingual-e5-small",
        dimension=3,
        aembed_passages=AsyncMock(return_value=[[0.1, 0.2, 0.3]]),
        aembed_batch=AsyncMock(return_value=[[0.1, 0.2, 0.3]]),
    )
    fake_llm = SimpleNamespace(
        agenerate_text=AsyncMock(
            return_value=SimpleNamespace(
                text="Grounded answer [1].",
                model="gemini-3.8-flash",
                provider_used="google",
                fallback_reason="none",
                prompt_tokens=20,
                completion_tokens=10,
                total_tokens=30,
            )
        )
    )

    ai_client = AIRequestClient(
        base_url="http://ai-service:8001",
        service_token=settings.internal_ai_service_token,
        transport=transport,
    )
    try:
        with (
            patch("app.ai_service.router.get_embedding_adapter", return_value=fake_adapter),
            patch("app.ai_service.router.get_gemini_adapter", return_value=fake_llm),
        ):
            embed_res = await ai_client.embed_texts({"texts": ["test passage"], "input_type": "passage"})
            assert embed_res["count"] == 1
            assert embed_res["dimension"] == 3

            sum_res = await ai_client.summarize(
                {
                    "user_id": str(uuid.uuid4()),
                    "plan_code": "pro",
                    "prompt": "Summarize this chapter.",
                }
            )
            assert sum_res["text"] == "Grounded answer [1]."
            assert sum_res["provider_used"] == "google"

        bad_client = AIRequestClient(
            base_url="http://ai-service:8001",
            service_token="invalid-token",
            transport=transport,
        )
        with pytest.raises(AIServiceClientError) as exc_info:
            await bad_client.embed_texts({"texts": ["blocked"]})
        assert exc_info.value.status_code == 403
        await bad_client.aclose()
    finally:
        await ai_client.aclose()

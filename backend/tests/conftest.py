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

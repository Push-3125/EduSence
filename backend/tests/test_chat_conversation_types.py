"""Regression test for Bug #1: chat conversation type validation (general | rag vs invalid course_qa)."""

import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from app.core.database import engine
from app.core.seed_demo import run_demo_seed
from app.main import app


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_chat_conversation_types_contract(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify backend enforces general|rag and accepts valid requests while rejecting course_qa."""
    monkeypatch.setattr(settings, "seed_demo_data", True)
    monkeypatch.setattr(settings, "demo_student_password", "Secret123!")
    monkeypatch.setattr(settings, "demo_admin_password", "Secret123!")
    await engine.dispose()
    try:
        try:
            await run_demo_seed()
        except Exception as exc:
            if os.getenv("REQUIRE_POSTGRES_TESTS") == "1":
                pytest.fail(f"[REQUIRE_POSTGRES_TESTS=1] Live PostgreSQL required: {exc}")
            pytest.skip(f"Live PostgreSQL unavailable for integration test: {exc}")

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # Authenticate demo student
            login_res = await client.post(
                "/api/v1/auth/login",
                json={"email": "student@edusense.vn", "password": "Secret123!"},
            )
            assert login_res.status_code == 200
            token = login_res.json()["data"]["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            # 1. Valid: general conversation
            gen_res = await client.post(
                "/api/v1/chat/conversations",
                json={"title": "General Conversation", "conversation_type": "general"},
                headers=headers,
            )
            assert gen_res.status_code == 201
            assert gen_res.json()["data"]["conversation_type"] == "general"

            # 2. Valid: rag conversation with course_id
            course_id = "68237b55-7d23-4df0-ad93-bcf5d5e9bf56"
            rag_res = await client.post(
                "/api/v1/chat/conversations",
                json={
                    "title": "RAG Course Conversation",
                    "course_id": course_id,
                    "conversation_type": "rag",
                },
                headers=headers,
            )
            assert rag_res.status_code == 201
            assert rag_res.json()["data"]["conversation_type"] == "rag"
            assert rag_res.json()["data"]["course_id"] == course_id

            # 3. Invalid: legacy / unmapped course_qa must return 422
            bad_res = await client.post(
                "/api/v1/chat/conversations",
                json={
                    "title": "Invalid Type Conversation",
                    "course_id": course_id,
                    "conversation_type": "course_qa",
                },
                headers=headers,
            )
            assert bad_res.status_code == 422
    finally:
        await engine.dispose()

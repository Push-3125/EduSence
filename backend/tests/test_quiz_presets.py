"""Regression test for Bug #2: question bank preset validation (chapter_review | midterm | final)."""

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
async def test_quiz_presets_contract(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify backend enforces chapter_review|midterm|final and rejects chapter_quiz."""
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
            login_res = await client.post(
                "/api/v1/auth/login",
                json={"email": "student@edusense.vn", "password": "Secret123!"},
            )
            assert login_res.status_code == 200
            token = login_res.json()["data"]["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            course_id = "68237b55-7d23-4df0-ad93-bcf5d5e9bf56"

            # 1. Direct unmapped frontend presets must return 422
            bad_presets = ["chapter_quiz", "midterm_exam", "final_exam", "unknown"]
            for bad in bad_presets:
                res = await client.post(
                    f"/api/v1/courses/{course_id}/question-banks/generate",
                    json={"preset": bad},
                    headers=headers,
                )
                assert res.status_code == 422, f"Preset '{bad}' should return 422 but got {res.status_code}"

            # 2. Approved presets schema validation: valid format passes payload validation
            # (Payload validation passes before hitting service/AI logic)
            for valid_preset in ["chapter_review", "midterm", "final"]:
                # Calling with invalid course UUID format should fail at UUID parse (422) not regex Field
                res_invalid_uuid = await client.post(
                    "/api/v1/courses/not-a-uuid/question-banks/generate",
                    json={"preset": valid_preset},
                    headers=headers,
                )
                assert res_invalid_uuid.status_code == 422
                err_data = res_invalid_uuid.json()
                details = err_data.get("error", {}).get("details", err_data.get("detail", []))
                err_locs = [d["loc"] for d in details]
                assert any("course_id" in loc for loc in err_locs)
                assert not any("preset" in loc for loc in err_locs)
    finally:
        await engine.dispose()

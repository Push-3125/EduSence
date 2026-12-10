"""Regression test for Bug #3: Study plan asynchronous generation and fast 202 response."""

import os
import sys
import time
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
async def test_study_plan_async_generation_contract(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify POST /api/v1/study-plans/generate returns 202 with job_id immediately (< 2s) and handles polling."""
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

            # 1. Invalid date range should return 422 immediately
            invalid_res = await client.post(
                "/api/v1/study-plans/generate",
                json={
                    "name": "Kế hoạch lỗi ngày",
                    "start_date": "2026-11-20",
                    "end_date": "2026-11-10",
                    "target_goals": "Mục tiêu test",
                },
                headers=headers,
            )
            assert invalid_res.status_code == 422
            err_msg = invalid_res.json().get("error", {}).get("message", "") or invalid_res.json().get("detail", "")
            assert "Invalid date range" in err_msg

            # 2. Asynchronous generation (sync=false, default) must return 202 in < 2 seconds
            t0 = time.perf_counter()
            async_res = await client.post(
                "/api/v1/study-plans/generate",
                json={
                    "name": "Lộ trình ôn thi bất đồng bộ",
                    "start_date": "2026-11-12",
                    "end_date": "2026-11-25",
                    "target_goals": "Ôn tập kiến thức nền tảng",
                },
                headers=headers,
            )
            elapsed = time.perf_counter() - t0
            assert elapsed < 2.0, f"Async generation took {elapsed:.2f}s, expected < 2.0s"
            assert async_res.status_code == 202, f"Expected 202 Accepted, got {async_res.status_code}: {async_res.text}"

            data = async_res.json()["data"]
            assert "job_id" in data
            assert data["status"] == "pending"
            job_id = data["job_id"]

            # 3. Poll job status via GET /api/v1/jobs/{job_id}
            job_res = await client.get(f"/api/v1/jobs/{job_id}", headers=headers)
            assert job_res.status_code == 200
            job_data = job_res.json()["data"]
            assert job_data["id"] == job_id
            assert job_data["job_type"] == "study_plan_generation"
            assert job_data["status"] in ("queued", "running", "completed", "succeeded")
    finally:
        await engine.dispose()

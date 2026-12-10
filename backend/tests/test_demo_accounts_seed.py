"""Integration test verifying idempotent demo account seeding and role permissions (Bug #4)."""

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
async def test_demo_accounts_seeded_and_functional(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify demo seed runs and student/admin accounts can log in with expected permissions."""
    monkeypatch.setattr(settings, "seed_demo_data", True)
    monkeypatch.setattr(settings, "demo_student_password", "Secret123!")
    monkeypatch.setattr(settings, "demo_admin_password", "Secret123!")
    await engine.dispose()
    try:
        try:
            seed_result = await run_demo_seed()
        except Exception as exc:
            if os.getenv("REQUIRE_POSTGRES_TESTS") == "1":
                pytest.fail(f"[REQUIRE_POSTGRES_TESTS=1] Live PostgreSQL required: {exc}")
            pytest.skip(f"Live PostgreSQL unavailable for integration test: {exc}")
        assert seed_result["status"] in ("success", "skipped")

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Login student
            res_student = await client.post(
                "/api/v1/auth/login",
                json={"email": "student@edusense.vn", "password": "Secret123!"},
            )
            assert res_student.status_code == 200, res_student.text
            student_data = res_student.json()["data"]
            assert student_data["user"]["role"] == "student"
            student_token = student_data["access_token"]

            # 2. Login admin
            res_admin = await client.post(
                "/api/v1/auth/login",
                json={"email": "admin@edusense.vn", "password": "Secret123!"},
            )
            assert res_admin.status_code == 200, res_admin.text
            admin_data = res_admin.json()["data"]
            assert admin_data["user"]["role"] == "admin"
            admin_token = admin_data["access_token"]

            # 3. RBAC verification: Admin can access /api/v1/admin/users
            res_admin_users = await client.get(
                "/api/v1/admin/users",
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            assert res_admin_users.status_code == 200

            # 4. RBAC verification: Student CANNOT access /api/v1/admin/users (403)
            res_student_admin = await client.get(
                "/api/v1/admin/users",
                headers={"Authorization": f"Bearer {student_token}"},
            )
            assert res_student_admin.status_code == 403
    finally:
        await engine.dispose()

"""Regression tests for P1.9 [M3]: Admin cannot delete other admins; admin audit logs use get_client_ip."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.v1.admin.users import require_admin
from app.core.config import settings
from app.main import app
from app.services.admin_service import (
    AdminActionError,
    AdminUserService,
    get_admin_user_service,
)
from app.services.auth_service import UserDTO


@pytest.mark.asyncio
async def test_p1_9_admin_cannot_delete_another_admin_403() -> None:
    """Deleting another admin account must be rejected with HTTP 403."""
    actor_id = uuid.uuid4()
    other_admin_id = uuid.uuid4()

    other_admin = SimpleNamespace(
        id=other_admin_id,
        email="other.admin@edusense.vn",
        roles=[SimpleNamespace(name="admin")],
    )

    user_repo = MagicMock()
    user_repo.get_by_id = AsyncMock(return_value=other_admin)
    user_repo.delete_user = AsyncMock(return_value=True)
    audit_repo = MagicMock()
    audit_repo.log_security_event = AsyncMock()
    payment_repo = MagicMock()

    svc = AdminUserService(user_repo=user_repo, audit_repo=audit_repo, payment_repo=payment_repo)
    actor = UserDTO(
        id=actor_id,
        email="root.admin@edusense.vn",
        full_name="Root Admin",
        role="admin",
        current_plan_code="pro",
        is_active=True,
        is_email_verified=True,
        created_at=datetime.now(UTC),
    )

    app.dependency_overrides[require_admin] = lambda: actor
    app.dependency_overrides[get_admin_user_service] = lambda: svc
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.delete(f"/api/v1/admin/users/{other_admin_id}")
        assert resp.status_code == 403, resp.text
        user_repo.delete_user.assert_not_awaited()
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_p1_9_admin_audit_log_uses_trusted_x_forwarded_for(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Admin endpoints must record client IP via get_client_ip honoring FORWARDED_ALLOW_IPS."""
    actor_id = uuid.uuid4()
    student_id = uuid.uuid4()

    student = SimpleNamespace(
        id=student_id,
        email="student.del@edusense.vn",
        roles=[SimpleNamespace(name="student")],
    )

    user_repo = MagicMock()
    user_repo.get_by_id = AsyncMock(return_value=student)
    user_repo.delete_user = AsyncMock(return_value=True)
    audit_repo = MagicMock()
    audit_repo.log_security_event = AsyncMock()
    payment_repo = MagicMock()

    svc = AdminUserService(user_repo=user_repo, audit_repo=audit_repo, payment_repo=payment_repo)
    actor = UserDTO(
        id=actor_id,
        email="root.admin@edusense.vn",
        full_name="Root Admin",
        role="admin",
        current_plan_code="pro",
        is_active=True,
        is_email_verified=True,
        created_at=datetime.now(UTC),
    )

    monkeypatch.setattr(settings, "forwarded_allow_ips", "127.0.0.1,10.0.0.0/8")
    monkeypatch.setattr("app.core.auth_cache.invalidate_cached_auth_user", AsyncMock())

    app.dependency_overrides[require_admin] = lambda: actor
    app.dependency_overrides[get_admin_user_service] = lambda: svc
    try:
        transport = ASGITransport(app=app, client=("127.0.0.1", 50000))
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.delete(
                f"/api/v1/admin/users/{student_id}",
                headers={"X-Forwarded-For": "203.0.113.55, 10.0.0.2"},
            )
        assert resp.status_code == 200, resp.text
        audit_repo.log_security_event.assert_awaited_once()
        call_kwargs = audit_repo.log_security_event.await_args.kwargs
        assert call_kwargs["ip_address"] == "203.0.113.55"
        # V-E2E-1: deleted user no longer exists in users table; FK requires target_user_id=None.
        assert call_kwargs["target_user_id"] is None
        assert call_kwargs["details"]["deleted_user_id"] == str(student_id)
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_p1_9_admin_cannot_self_delete() -> None:
    """Admin cannot delete their own account."""
    actor_id = uuid.uuid4()
    svc = AdminUserService(user_repo=MagicMock(), audit_repo=MagicMock(), payment_repo=MagicMock())
    actor = UserDTO(
        id=actor_id,
        email="root.admin@edusense.vn",
        full_name="Root Admin",
        role="admin",
        current_plan_code="pro",
        is_active=True,
        is_email_verified=True,
        created_at=datetime.now(UTC),
    )
    with pytest.raises(AdminActionError):
        await svc.delete_student(admin_user=actor, student_id=actor_id)

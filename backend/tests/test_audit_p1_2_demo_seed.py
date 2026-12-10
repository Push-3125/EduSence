"""Regression tests for P1.2 [N1]: Demo seed safety, idempotency, and removal from API lifespan."""

from __future__ import annotations

import inspect
import logging
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core import lifespan as lifespan_module
from app.core import seed_demo
from app.core.config import settings
from app.core.security import verify_password
from app.models.user import Role, User, UserProfile, UserRole


def test_p1_2_lifespan_does_not_call_demo_seed() -> None:
    """API startup lifespan must never execute demo seeding."""
    source = inspect.getsource(lifespan_module.lifespan)
    assert "run_demo_seed" not in source
    assert "seed_demo" not in source


def test_p1_2_no_hardcoded_demo_password_in_seed_module() -> None:
    """seed_demo.py must not contain hardcoded demo password literals."""
    source = inspect.getsource(seed_demo)
    assert "Secret123!" not in source
    assert not hasattr(seed_demo, "DEFAULT_DEMO_PASSWORD")


@pytest.mark.asyncio
async def test_p1_2_production_without_admin_password_skips_admin_and_warns(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """In production with SEED_DEMO_DATA=true and missing/placeholder password, never create admin."""
    student_role = Role(id=uuid.uuid4(), name="student", description="Student")
    admin_role = Role(id=uuid.uuid4(), name="admin", description="Admin")

    added_objects: list[object] = []

    class _FakeScalarResult:
        def __init__(self, value: object) -> None:
            self._value = value

        def scalar_one_or_none(self) -> object:
            return self._value

    call_idx = 0

    async def _fake_execute(stmt: object, *args: object, **kwargs: object) -> _FakeScalarResult:
        nonlocal call_idx
        sql = str(stmt)
        if "FROM roles" in sql:
            call_idx += 1
            return _FakeScalarResult(student_role if call_idx == 1 else admin_role)
        return _FakeScalarResult(None)

    session = MagicMock()
    session.execute = AsyncMock(side_effect=_fake_execute)
    session.flush = AsyncMock()
    session.add = MagicMock(side_effect=lambda obj: added_objects.append(obj))

    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "seed_demo_data", True, raising=False)
    monkeypatch.setattr(settings, "demo_admin_password", "", raising=False)
    monkeypatch.setattr(settings, "demo_student_password", "changeme", raising=False)
    monkeypatch.setattr(seed_demo, "invalidate_cached_auth_user", AsyncMock())

    with caplog.at_level(logging.WARNING, logger="edusense.seed"):
        result = await seed_demo.seed_demo_accounts(session)

    created_users = [obj for obj in added_objects if isinstance(obj, User)]
    assert created_users == []
    assert result["status"] in ("skipped", "success")
    assert any("DEMO_ADMIN_PASSWORD" in rec.message for rec in caplog.records)


@pytest.mark.asyncio
async def test_p1_2_seed_is_idempotent_and_preserves_existing_password(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Running seed twice does not duplicate accounts or overwrite an existing user's password."""
    student_role = Role(id=uuid.uuid4(), name="student", description="Student")
    admin_role = Role(id=uuid.uuid4(), name="admin", description="Admin")

    users_by_email: dict[str, User] = {}
    profiles_by_uid: dict[uuid.UUID, UserProfile] = {}
    user_roles: set[tuple[uuid.UUID, uuid.UUID]] = set()
    courses_by_id: dict[uuid.UUID, object] = {}

    class _FakeScalarResult:
        def __init__(self, value: object) -> None:
            self._value = value

        def scalar_one_or_none(self) -> object:
            return self._value

    async def _fake_execute(stmt: object, *args: object, **kwargs: object) -> _FakeScalarResult:
        compiled = stmt.compile()
        sql = str(compiled)
        params = compiled.params
        if "FROM roles" in sql:
            role_name = next(iter(params.values()), None)
            return _FakeScalarResult(student_role if role_name == "student" else admin_role)
        if "FROM users" in sql:
            email = next(iter(params.values()), None)
            return _FakeScalarResult(users_by_email.get(email))
        if "FROM user_profiles" in sql:
            uid = next(iter(params.values()), None)
            return _FakeScalarResult(profiles_by_uid.get(uid))
        if "FROM user_roles" in sql:
            vals = list(params.values())
            found = (vals[0], vals[1]) in user_roles if len(vals) >= 2 else False
            return _FakeScalarResult(object() if found else None)
        if "FROM courses" in sql:
            cid = next(iter(params.values()), None)
            return _FakeScalarResult(courses_by_id.get(cid))
        return _FakeScalarResult(None)

    def _fake_add(obj: object) -> None:
        if isinstance(obj, User):
            if obj.id is None:
                obj.id = uuid.uuid4()
            users_by_email[obj.email] = obj
        elif isinstance(obj, UserProfile):
            profiles_by_uid[obj.user_id] = obj
        elif isinstance(obj, UserRole):
            user_roles.add((obj.user_id, obj.role_id))
        elif hasattr(obj, "course_code"):
            courses_by_id[obj.id] = obj

    session = MagicMock()
    session.execute = AsyncMock(side_effect=_fake_execute)
    session.flush = AsyncMock()
    session.add = MagicMock(side_effect=_fake_add)

    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "seed_demo_data", True, raising=False)
    monkeypatch.setattr(settings, "demo_admin_password", "StrongAdminPass#2026", raising=False)
    monkeypatch.setattr(settings, "demo_student_password", "StrongStudentPass#2026", raising=False)
    monkeypatch.setattr(seed_demo, "invalidate_cached_auth_user", AsyncMock())

    res1 = await seed_demo.seed_demo_accounts(session)
    assert res1["status"] == "success"
    assert len(users_by_email) == 4

    # Simulate user changing their password before second seed run
    student_user = users_by_email[seed_demo.DEMO_STUDENT_EMAIL]
    original_hash = student_user.password_hash
    assert verify_password("StrongStudentPass#2026", original_hash)
    custom_hash = seed_demo.hash_password("UserCustomPassword!999")
    student_user.password_hash = custom_hash

    res2 = await seed_demo.seed_demo_accounts(session)
    assert res2["status"] == "success"
    assert len(users_by_email) == 4
    # Existing user's password must NOT be overwritten
    assert users_by_email[seed_demo.DEMO_STUDENT_EMAIL].password_hash == custom_hash

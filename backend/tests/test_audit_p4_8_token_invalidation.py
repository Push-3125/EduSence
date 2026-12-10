"""Tests for P4.8 [H7]: immediate access token invalidation via Redis token_invalid_before."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from redis.exceptions import RedisError

from app.core.auth_cache import is_token_invalidated, set_token_invalid_before
from app.core.security import create_access_token, get_current_user, hash_password
from app.services.auth_service import AuthService


def _make_fake_user(user_id: uuid.UUID, password: str) -> SimpleNamespace:
    return SimpleNamespace(
        id=user_id,
        email="student@edusense.edu",
        password_hash=hash_password(password),
        is_active=True,
        is_email_verified=True,
        current_plan_code="free",
        created_at=datetime.now(UTC),
        roles=[SimpleNamespace(name="student")],
        profile=SimpleNamespace(full_name="Test Student", display_name="Test", avatar_url=None),
    )


@pytest.mark.asyncio
async def test_change_password_immediately_invalidates_old_access_token() -> None:
    """Old access token gets 401 right after change_password; newly issued token stays valid."""
    uid = uuid.uuid4()
    user = _make_fake_user(uid, "OldPass123!")

    user_repo = MagicMock()
    user_repo.get_by_id = AsyncMock(return_value=user)
    user_repo.update_user_password = AsyncMock()
    user_repo.revoke_all_user_sessions = AsyncMock()
    user_repo.create_refresh_session = AsyncMock()

    old_token = create_access_token(subject=str(uid))
    # Old token works before password change
    before = await get_current_user(
        credentials=HTTPAuthorizationCredentials(scheme="Bearer", credentials=old_token),
        user_repo=user_repo,
    )
    assert before.id == uid

    auth_service = AuthService(user_repo=user_repo)
    tokens = await auth_service.change_password(
        user_id=uid,
        current_password="OldPass123!",
        new_password="NewStrongPass456!",
    )

    # Old access token is immediately rejected with 401
    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(
            credentials=HTTPAuthorizationCredentials(scheme="Bearer", credentials=old_token),
            user_repo=user_repo,
        )
    assert exc_info.value.status_code == 401

    # Fresh access token returned by change_password succeeds
    after = await get_current_user(
        credentials=HTTPAuthorizationCredentials(scheme="Bearer", credentials=tokens.access_token),
        user_repo=user_repo,
    )
    assert after.id == uid


@pytest.mark.asyncio
async def test_token_invalidation_fails_open_with_warning_when_redis_down(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Per P4.8 default policy, Redis failure during invalidation check fails open and logs warning."""
    uid = uuid.uuid4()
    broken_redis = MagicMock()
    broken_redis.get = AsyncMock(side_effect=RedisError("redis down"))
    broken_redis.set = AsyncMock(side_effect=RedisError("redis down"))

    with patch("app.core.auth_cache.get_redis_client", return_value=broken_redis):
        await set_token_invalid_before(uid)
        invalidated = await is_token_invalidated(uid, 1000.0)

    assert invalidated is False
    assert any("token_invalid_before" in rec.message for rec in caplog.records)

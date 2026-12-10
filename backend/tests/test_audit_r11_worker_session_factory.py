"""Regression tests for R-11: worker-loop helpers must use get_worker_session_factory() (NullPool)."""

from __future__ import annotations

import asyncio
import uuid
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.database import set_worker_event_loop_id
from app.services.plan_entitlements import get_all_plan_entitlements, get_cached_quota_policy
from app.services.token_budget_service import TokenBudgetService


@pytest.mark.asyncio
async def test_r11_token_budget_quota_warning_uses_worker_session_factory_in_worker_loop() -> None:
    """R-11: _maybe_emit_quota_warning inside Celery worker loop must use get_worker_session_factory()."""
    worker_factory_used = False
    global_factory_used = False

    mock_session = MagicMock()
    mock_session.commit = AsyncMock()

    @asynccontextmanager
    async def _worker_factory():
        nonlocal worker_factory_used
        worker_factory_used = True
        yield mock_session

    @asynccontextmanager
    async def _global_factory():
        nonlocal global_factory_used
        global_factory_used = True
        yield mock_session

    loop_id = id(asyncio.get_running_loop())
    set_worker_event_loop_id(loop_id)
    try:
        svc = TokenBudgetService(redis_client=None)
        with (
            patch("app.core.database.async_session_factory", _global_factory),
            patch("app.core.database.get_worker_session_factory", return_value=_worker_factory),
            patch(
                "app.services.notification_service.NotificationService.notify_ai_quota_warning",
                new=AsyncMock(return_value=MagicMock()),
            ),
        ):
            await svc._maybe_emit_quota_warning(user_id=uuid.uuid4(), used=90, limit=100)
    finally:
        set_worker_event_loop_id(None)

    assert global_factory_used is False, "Global pooled async_session_factory was used inside worker loop!"
    assert worker_factory_used is True, "Worker NullPool session factory was not used inside worker loop!"


@pytest.mark.asyncio
async def test_r11_plan_entitlements_uses_worker_session_factory_in_worker_loop() -> None:
    """R-11: get_cached_quota_policy and get_all_plan_entitlements must use worker session factory in worker loop."""
    worker_calls = 0
    global_calls = 0

    mock_session = MagicMock()

    @asynccontextmanager
    async def _worker_factory():
        nonlocal worker_calls
        worker_calls += 1
        yield mock_session

    @asynccontextmanager
    async def _global_factory():
        nonlocal global_calls
        global_calls += 1
        yield mock_session

    loop_id = id(asyncio.get_running_loop())
    set_worker_event_loop_id(loop_id)
    try:
        with (
            patch("app.services.plan_entitlements._is_test_env", return_value=False),
            patch("app.services.plan_entitlements.async_session_factory", _global_factory),
            patch("app.core.database.get_worker_session_factory", return_value=_worker_factory),
            patch(
                "app.services.plan_entitlements.QuotaPolicyRepository.get_by_plan_code",
                new=AsyncMock(return_value=None),
            ),
            patch(
                "app.services.plan_entitlements.QuotaPolicyRepository.get_system_setting_json",
                new=AsyncMock(return_value=None),
            ),
        ):
            await get_cached_quota_policy("free", redis_client=None, allow_db_fallback=True)
            await get_all_plan_entitlements(redis_client=None, allow_db_fallback=True)
    finally:
        set_worker_event_loop_id(None)

    assert global_calls == 0, f"Global pooled async_session_factory was used {global_calls} times in worker loop!"
    assert worker_calls == 2, f"Expected worker session factory to be used twice, got {worker_calls}"

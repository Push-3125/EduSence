"""Regression tests for P3.3 [M4][H10]: Single lazy worker AsyncEngine and usage_logger worker routing."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from app.core.ai_types import ai_usage_context
from app.core.database import (
    create_worker_session_factory,
    dispose_worker_engine,
    get_worker_session_factory,
)
from app.providers import usage_logger
from app.worker.async_runner import run_async

APP_ROOT = Path(__file__).resolve().parent.parent / "app"


def test_p3_3_single_worker_engine_definition_and_shared_singleton() -> None:
    """Only core/database.py defines create_async_engine; worker factory returns a shared singleton."""
    hits: list[str] = []
    for py_file in sorted(APP_ROOT.rglob("*.py")):
        text = py_file.read_text(encoding="utf-8")
        if "create_async_engine(" in text:
            hits.append(py_file.relative_to(APP_ROOT).as_posix())
    assert hits == ["core/database.py"], f"Unexpected create_async_engine sites: {hits}"

    f1 = create_worker_session_factory()
    f2 = get_worker_session_factory()
    assert f1 is f2
    run_async(dispose_worker_engine)


def test_p3_3_usage_logger_uses_worker_session_factory_inside_worker_loop(
    monkeypatch,
) -> None:
    """auto_persist_adapter_usage must use worker NullPool factory when called inside worker loop."""
    used_worker_factory = False
    used_api_factory = False

    fake_session = MagicMock()
    fake_session.commit = AsyncMock()
    fake_session.add = MagicMock()
    fake_session.flush = AsyncMock()

    @asynccontextmanager
    async def _worker_ctx():
        nonlocal used_worker_factory
        used_worker_factory = True
        yield fake_session

    @asynccontextmanager
    async def _api_ctx():
        nonlocal used_api_factory
        used_api_factory = True
        yield fake_session

    monkeypatch.setattr(usage_logger, "get_worker_session_factory", lambda: _worker_ctx)
    monkeypatch.setattr(usage_logger, "async_session_factory", _api_ctx)
    monkeypatch.setattr(usage_logger, "get_redis_client", lambda: None)

    async def _run_in_worker() -> None:
        with ai_usage_context(user_id=uuid.uuid4(), feature="summary", auto_persist=True):
            await usage_logger.auto_persist_adapter_usage(
                model_name="deepseek-chat",
                prompt_tokens=10,
                completion_tokens=5,
                total_tokens=15,
            )

    run_async(_run_in_worker)
    assert used_worker_factory is True
    assert used_api_factory is False

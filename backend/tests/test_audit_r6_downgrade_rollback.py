"""Regression tests for R-6: downgrade_task must rollback before marking FAILED / committing."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.worker.idempotency import IdempotencyGuard, set_idempotency_guard
from app.worker.tasks.downgrade_task import scan_and_downgrade_expired_subscriptions


class _DummyRedis:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    def set(self, name: str, value: str, ex: float | None = None, nx: bool = False) -> bool:
        if nx and name in self.store:
            return False
        self.store[name] = value
        return True

    def get(self, name: str) -> str | None:
        return self.store.get(name)

    def delete(self, *names: str) -> int:
        count = 0
        for n in names:
            if n in self.store:
                del self.store[n]
                count += 1
        return count


def test_r6_downgrade_rolls_back_partial_writes_before_marking_failed() -> None:
    """R-6: notif_repo.create failure must call session.rollback() before mark_status/commit."""
    set_idempotency_guard(IdempotencyGuard(redis_client=_DummyRedis()))
    try:
        call_order: list[str] = []
        sub = SimpleNamespace(id=uuid.uuid4(), user_id=uuid.uuid4())

        # Create a session class whose __module__ starts with "sqlalchemy" to exercise use_pg_idempotency=True
        class _FakeSASession:
            __module__ = "sqlalchemy.ext.asyncio.session"

            def __init__(self) -> None:
                self.pending_downgrade_flushed = False
                self.committed_downgrade = False

            async def rollback(self) -> None:
                call_order.append("rollback")
                self.pending_downgrade_flushed = False

            async def commit(self) -> None:
                call_order.append("commit")
                if self.pending_downgrade_flushed:
                    self.committed_downgrade = True

        fake_session = _FakeSASession()

        @asynccontextmanager
        async def _fake_session_factory():
            yield fake_session

        mock_payment_repo = MagicMock()
        mock_payment_repo.get_expired_active_subscriptions = AsyncMock(return_value=[sub])

        async def _downgrade(**kwargs):
            fake_session.pending_downgrade_flushed = True
            return True

        mock_payment_repo.batch_downgrade_subscription = AsyncMock(side_effect=_downgrade)

        mock_notif_repo = MagicMock()
        mock_notif_repo.create = AsyncMock(side_effect=RuntimeError("Notification DB insert failed"))

        mock_idemp_repo = MagicMock()
        mock_idemp_repo.acquire = AsyncMock(return_value=True)

        async def _mark_status(**kwargs):
            call_order.append(f"mark_status:{kwargs.get('status')}")
            return None

        mock_idemp_repo.mark_status = AsyncMock(side_effect=_mark_status)

        with (
            patch("app.worker.tasks.downgrade_task.async_session_factory", _fake_session_factory),
            patch("app.worker.tasks.downgrade_task.PaymentRepository", return_value=mock_payment_repo),
            patch("app.worker.tasks.downgrade_task.NotificationRepository", return_value=mock_notif_repo),
            patch("app.worker.tasks.downgrade_task.TaskIdempotencyRepository", return_value=mock_idemp_repo),
        ):
            with pytest.raises(RuntimeError, match="Notification DB insert failed"):
                scan_and_downgrade_expired_subscriptions(run_key=f"r6_test_{uuid.uuid4().hex}")

        assert fake_session.committed_downgrade is False, (
            "Partial downgrade was committed even though notif_repo.create raised!"
        )
        assert call_order[:2] == ["rollback", "mark_status:FAILED"], (
            f"Expected rollback before mark_status:FAILED, got {call_order}"
        )
    finally:
        set_idempotency_guard(None)

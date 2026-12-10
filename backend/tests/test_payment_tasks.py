"""Unit and integration test suite for payment Celery worker tasks and idempotency guard.

Validates:
- Invariant 8: Every worker task passes through the Idempotency Guard before execution.
- Idempotency key extraction for payment webhook sweep.
- Duplicate task invocations with identical run_key are intercepted and skipped.
- Failed executions allow retry.
- Celery task registration and error handling.
"""

from __future__ import annotations

import sys
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# Ensure backend root is on sys.path
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.worker.celery_app import celery_app
from app.worker.idempotency import (
    IdempotencyGuard,
    IdempotencyStatus,
    set_idempotency_guard,
)
from app.worker.tasks.payment_tasks import (
    _async_scan_and_retry_webhook_events,
    _extract_payment_sweep_key,
    _extract_reconcile_key,
    reconcile_sepay_transactions,
    scan_and_retry_webhook_events,
)

# ---------------------------------------------------------------------------
# Test Doubles
# ---------------------------------------------------------------------------


class MockRedisClient:
    """In-memory mock Redis client supporting TTL and atomic SET NX operations."""

    def __init__(self) -> None:
        self.store: dict[str, str] = {}
        self.expires_at: dict[str, float] = {}

    def set(
        self,
        name: str,
        value: Any,
        ex: float | None = None,
        nx: bool = False,
    ) -> bool:
        if nx and name in self.store:
            return False
        self.store[name] = str(value)
        return True

    def get(self, name: str) -> str | None:
        return self.store.get(name)

    def delete(self, *names: str) -> int:
        count = 0
        for name in names:
            if name in self.store:
                del self.store[name]
                count += 1
        return count


@pytest.fixture(autouse=True)
def reset_globals() -> Any:
    """Reset global idempotency guard with in-memory redis double before each test."""
    mock_redis = MockRedisClient()
    guard = IdempotencyGuard(redis_client=mock_redis)
    set_idempotency_guard(guard)

    yield

    set_idempotency_guard(None)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_payment_sweep_key_extractor() -> None:
    """Verify _extract_payment_sweep_key resolves run_key from kwargs, args, or generates uuid."""
    # From kwargs
    assert _extract_payment_sweep_key(run_key="sweep_manual_01") == "sweep_manual_01"

    # From positional args
    assert _extract_payment_sweep_key("test_batch_99") == "test_batch_99"
    assert _extract_payment_sweep_key("run_hourly_01") == "run_hourly_01"

    # Fallback deterministic 5-minute time-bucket generation (P3.4)
    auto_key = _extract_payment_sweep_key()
    assert auto_key.startswith("payment_sweep:")


def test_payment_task_celery_registration() -> None:
    """Verify scan_and_retry_webhook_events is registered on the Celery application."""
    task_name = "app.worker.tasks.payment_tasks.scan_and_retry_webhook_events"
    assert task_name in celery_app.tasks
    task = celery_app.tasks[task_name]
    assert task.max_retries == 3
    assert task.default_retry_delay == 60


def test_scan_and_retry_webhook_events_idempotency_duplicate_run_key_skipped() -> None:
    """Duplicate task execution with identical run_key is intercepted by IdempotencyGuard."""
    task_key = "run_payment_sweep_101"
    mock_sweep_result = {"scanned": 3, "retried": 2, "max_retried": 1}

    with patch(
        "app.worker.tasks.payment_tasks._async_scan_and_retry_webhook_events",
        new=AsyncMock(return_value=mock_sweep_result),
    ) as mock_async_core:
        # First execution: successfully acquires lock, executes, marks completed
        result1 = scan_and_retry_webhook_events(run_key=task_key, limit=20)
        assert result1 == mock_sweep_result
        assert mock_async_core.call_count == 1

        # Check guard status is COMPLETED
        from app.worker.idempotency import get_idempotency_guard
        guard = get_idempotency_guard()
        status = guard.get_status(key=task_key, task_name="payment_webhook_sweep")
        assert status == IdempotencyStatus.COMPLETED.value

        # Second execution with identical run_key is intercepted
        result2 = scan_and_retry_webhook_events(run_key=task_key, limit=20)
        assert result2 is None  # Skipped by @idempotent_task on_duplicate default
        # Underlying async function MUST NOT have been called a second time
        assert mock_async_core.call_count == 1


def test_scan_and_retry_webhook_events_different_run_keys_both_execute() -> None:
    """Different run_keys are treated as distinct tasks and both execute."""
    with patch(
        "app.worker.tasks.payment_tasks._async_scan_and_retry_webhook_events",
        new=AsyncMock(return_value={"scanned": 0, "retried": 0, "max_retried": 0}),
    ) as mock_async_core:
        res1 = scan_and_retry_webhook_events(run_key="sweep_batch_A")
        res2 = scan_and_retry_webhook_events(run_key="sweep_batch_B")

        assert res1 is not None
        assert res2 is not None
        assert mock_async_core.call_count == 2


def test_scan_and_retry_webhook_events_failure_allows_retry() -> None:
    """When task execution fails, the lock is released or marked failed, allowing retry."""
    task_key = "run_fail_and_retry_001"

    # First attempt: raises exception
    with patch(
        "app.worker.tasks.payment_tasks._async_scan_and_retry_webhook_events",
        new=AsyncMock(side_effect=RuntimeError("Database connection lost")),
    ), pytest.raises(RuntimeError, match="Database connection lost"):
        scan_and_retry_webhook_events(run_key=task_key)

    # Second attempt: succeeds
    with patch(
        "app.worker.tasks.payment_tasks._async_scan_and_retry_webhook_events",
        new=AsyncMock(return_value={"scanned": 1, "retried": 1, "max_retried": 0}),
    ) as mock_retry:
        retry_result = scan_and_retry_webhook_events(run_key=task_key)
        assert retry_result is not None
        assert retry_result["retried"] == 1
        assert mock_retry.call_count == 1


@pytest.mark.asyncio
async def test_async_scan_and_retry_webhook_events_logic() -> None:
    """Verify _async_scan_and_retry_webhook_events handles max retries and reprocessing correctly."""
    # Event 1: normal retry (< 5)
    mock_event_1 = MagicMock()
    mock_event_1.id = "ev_01"
    mock_event_1.retry_count = 2
    mock_event_1.raw_payload = {"id": "sep_01", "transferAmount": 100000}
    mock_event_1.filtered_headers = {}
    mock_event_1.created_at = None

    # Event 2: exceeded max retries (>= 5)
    mock_event_2 = MagicMock()
    mock_event_2.id = "ev_02"
    mock_event_2.retry_count = 5
    mock_event_2.sepay_transaction_id = "sep_02"
    mock_event_2.reference_code = "REF02"
    mock_event_2.transfer_amount = 200000

    mock_repo = AsyncMock()
    mock_repo.get_stale_or_pending_webhook_events.return_value = [mock_event_1, mock_event_2]
    mock_repo.update_webhook_event_status.return_value = None
    mock_repo.notify_admins_for_review.return_value = None

    mock_service = AsyncMock()
    mock_process_res = MagicMock()
    mock_process_res.status = "processed"
    mock_process_res.outcome = "subscription_activated"
    mock_service.process_sepay_webhook.return_value = mock_process_res
    mock_service._send_admin_alert_email = MagicMock()

    @asynccontextmanager
    async def mock_async_session() -> AsyncGenerator[AsyncMock, None]:
        yield AsyncMock()

    with patch(
        "app.worker.tasks.payment_tasks.async_session_factory",
        side_effect=mock_async_session,
    ), patch(
        "app.worker.tasks.payment_tasks.PaymentRepository",
        return_value=mock_repo,
    ), patch(
        "app.worker.tasks.payment_tasks.PaymentService",
        return_value=mock_service,
    ):
        result = await _async_scan_and_retry_webhook_events(limit=10)

        assert result["scanned"] == 2
        assert result["retried"] == 1
        assert result["max_retried"] == 1

        # Event 2 was escalated to needs_review
        mock_repo.update_webhook_event_status.assert_called_once_with(
            mock_event_2.id,
            status="needs_review",
            outcome="max_retries_exceeded",
            error_message="Exceeded maximum retries (5)",
        )
        mock_service._send_admin_alert_email.assert_called_once()

        # Event 1 was processed
        mock_service.process_sepay_webhook.assert_called_once()


def test_reconcile_task_celery_registration_and_idempotency() -> None:
    """Verify reconcile_sepay_transactions is registered on Celery and guarded by IdempotencyGuard."""
    task_name = "app.worker.tasks.payment_tasks.reconcile_sepay_transactions"
    assert task_name in celery_app.tasks
    task = celery_app.tasks[task_name]
    assert task.max_retries == 3
    assert "reconcile-sepay-transactions-every-15-minutes" in celery_app.conf.beat_schedule
    assert _extract_reconcile_key(run_key="rec_01") == "rec_01"

    mock_res = {"skipped": False, "fetched": 2, "matched": 1, "activated": 1, "already_completed": 0}
    with patch(
        "app.worker.tasks.payment_tasks._async_reconcile_sepay_transactions",
        new=AsyncMock(return_value=mock_res),
    ) as mock_core:
        first = reconcile_sepay_transactions(run_key="rec_dedup_1", lookback_hours=12)
        second = reconcile_sepay_transactions(run_key="rec_dedup_1", lookback_hours=12)
        assert first == mock_res
        assert second is None
        assert mock_core.call_count == 1

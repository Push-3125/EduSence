"""Regression tests for R-1: Celery webhook retry must bypass auth when HMAC mode is active."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.config import Settings
from app.repositories.payment_repo import PaymentWebhookEvent
from app.worker.tasks.payment_tasks import _async_scan_and_retry_webhook_events
from tests.test_sepay_webhook import FakePaymentRepository


@pytest.mark.asyncio
async def test_r1_retry_webhook_event_succeeds_under_hmac_mode() -> None:
    """R-1: scan_and_retry_webhook_events must pass _skip_auth=True so HMAC-only mode does not 401."""
    fake_repo = FakePaymentRepository()
    user_id = uuid.uuid4()
    pro_plan = await fake_repo.get_plan_by_code("pro")
    assert pro_plan is not None
    tx, _sub = await fake_repo.create_payment_order(
        user_id=user_id,
        plan_id=pro_plan.id,
        amount_vnd=pro_plan.price_vnd,
        reference_code="EDU11223344",
    )

    # Simulate a previously authenticated webhook event that failed transiently in Phase 2.
    # Its filtered_headers intentionally omits X-SePay-Signature / Authorization (stripped at Phase 1).
    failed_event = PaymentWebhookEvent(
        id=uuid.uuid4(),
        provider="sepay",
        sepay_transaction_id="sepay_hmac_retry_001",
        reference_code=tx.reference_code,
        transfer_amount=pro_plan.price_vnd,
        transfer_type="in",
        raw_payload={
            "id": "sepay_hmac_retry_001",
            "transferType": "in",
            "transferAmount": pro_plan.price_vnd,
            "content": f"Thanh toan {tx.reference_code}",
        },
        filtered_headers={"content-type": "application/json"},
        status="failed",
        retry_count=1,
        created_at=datetime.now(UTC),
    )
    fake_repo.events["sepay:sepay_hmac_retry_001"] = failed_event

    async def _get_stale(*, lock_timeout_seconds: int = 300, limit: int = 50) -> list[PaymentWebhookEvent]:
        return [failed_event]

    fake_repo.get_stale_or_pending_webhook_events = _get_stale  # type: ignore[method-assign]

    mock_session = MagicMock()
    mock_session.commit = AsyncMock()
    mock_session.rollback = AsyncMock()

    @asynccontextmanager
    async def _fake_session_factory():
        yield mock_session

    hmac_settings = Settings(
        app_env="test",
        payments_enabled=True,
        sepay_webhook_secret="super-secret-hmac-key-for-prod",
        sepay_api_key="legacy-api-key",
        sepay_account_number="",
        sepay_bank_code="MB",
    )

    with (
        patch("app.worker.tasks.payment_tasks.async_session_factory", _fake_session_factory),
        patch("app.worker.tasks.payment_tasks.PaymentRepository", return_value=fake_repo),
        patch("app.worker.tasks.payment_tasks.settings", hmac_settings),
    ):
        result = await _async_scan_and_retry_webhook_events(limit=10)

    assert result["scanned"] == 1
    assert result["retried"] == 1
    mock_session.rollback.assert_not_awaited()
    mock_session.commit.assert_awaited_once()
    assert failed_event.status == "processed"
    assert tx.status == "completed"

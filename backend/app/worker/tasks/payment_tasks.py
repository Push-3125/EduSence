"""Celery worker task for scanning and retrying stale or failed payment webhook events (Section 3.1)."""

from __future__ import annotations

import logging
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime
from typing import Any, TypeVar

from app.core.config import settings
from app.core.database import create_worker_session_factory

async_session_factory = create_worker_session_factory()
from app.repositories.payment_repo import PaymentRepository
from app.services.payment_service import PaymentService
from app.worker.async_runner import run_async
from app.worker.celery_app import TRANSIENT_TASK_EXCEPTIONS, celery_app
from app.worker.idempotency import idempotent_task

logger = logging.getLogger("edusense.worker.payments")

T = TypeVar("T")


def _run_async(coro_fn: Callable[[], Coroutine[Any, Any, T]]) -> T:
    """Delegate to unified Celery worker event-loop runner (P3.2)."""
    return run_async(coro_fn)


def _extract_payment_sweep_key(*args: Any, **kwargs: Any) -> str:
    """Extract or generate task idempotency key for payment webhook sweep."""
    if kwargs.get("run_key"):
        return str(kwargs["run_key"])
    for arg in args:
        if isinstance(arg, str) and (
            arg.startswith(("sweep_", "test_", "run_")) or len(arg) > 0
        ):
            return arg
    now = datetime.now(UTC)
    return f"payment_sweep:{now.strftime('%Y-%m-%d-%H')}:{now.minute // 5:02d}"


async def _async_scan_and_retry_webhook_events(limit: int = 50) -> dict[str, Any]:
    """Async core to scan and retry stale or failed webhook events."""
    lock_timeout = getattr(settings, "webhook_event_lock_timeout_seconds", 300)
    scanned_count = 0
    retried_count = 0
    max_retried_count = 0

    async with async_session_factory() as session:
        repo = PaymentRepository(session)
        service = PaymentService(payment_repo=repo, settings_obj=settings)
        events = await repo.get_stale_or_pending_webhook_events(
            lock_timeout_seconds=lock_timeout, limit=limit
        )
        scanned_count = len(events)

        for event in events:
            # If retry_count >= 5 -> route to needs_review permanently (Section 3.1)
            if event.retry_count >= 5:
                logger.warning(
                    "Webhook event %s exceeded max retries (%d >= 5) -> needs_review.",
                    event.id,
                    event.retry_count,
                )
                await repo.update_webhook_event_status(
                    event.id,
                    status="needs_review",
                    outcome="max_retries_exceeded",
                    error_message=f"Exceeded maximum retries ({event.retry_count})",
                )
                await repo.notify_admins_for_review(
                    sepay_transaction_id=event.sepay_transaction_id,
                    reference_code=event.reference_code,
                    transfer_amount=event.transfer_amount,
                    review_reason="max_retries_exceeded",
                )
                service._send_admin_alert_email(
                    sepay_transaction_id=event.sepay_transaction_id,
                    reference_code=event.reference_code,
                    transfer_amount=event.transfer_amount,
                    review_reason="max_retries_exceeded",
                )
                await session.commit()
                max_retried_count += 1
                continue

            # Otherwise, claim and reprocess using service.process_sepay_webhook.
            # Events persisted in payment_webhook_events already passed ingress auth (HMAC or API key).
            try:
                res = await service.process_sepay_webhook(
                    payload=event.raw_payload,
                    headers=event.filtered_headers,
                    received_at=event.created_at,
                    _skip_auth=True,
                )
                await session.commit()
                retried_count += 1
                logger.info(
                    "Retried webhook event %s result: status=%s, outcome=%s",
                    event.id,
                    res.status,
                    res.outcome,
                )
            except Exception as exc:
                await session.rollback()
                logger.error("Error retrying webhook event %s: %s", event.id, exc)

    return {
        "scanned": scanned_count,
        "retried": retried_count,
        "max_retried": max_retried_count,
    }


@celery_app.task(
    name="app.worker.tasks.payment_tasks.scan_and_retry_webhook_events",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
    autoretry_for=TRANSIENT_TASK_EXCEPTIONS,
    retry_backoff=True,
    retry_jitter=True,
    soft_time_limit=180,
    time_limit=240,
)
@idempotent_task(
    task_type="payment_webhook_sweep",
    key_extractor=_extract_payment_sweep_key,
)
def scan_and_retry_webhook_events(
    self: Any = None,
    limit: int = 50,
    run_key: str | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Celery task executing periodic scan and retry of stuck webhook events (Section 3.1)."""
    return _run_async(lambda: _async_scan_and_retry_webhook_events(limit=limit))


def _extract_reconcile_key(*args: Any, **kwargs: Any) -> str:
    """Extract or generate task idempotency key for SePay API v2 reconciliation."""
    if kwargs.get("run_key"):
        return str(kwargs["run_key"])
    for arg in args:
        if isinstance(arg, str) and len(arg) > 0:
            return arg
    now = datetime.now(UTC)
    return f"payment_reconcile:{now.strftime('%Y-%m-%d-%H')}:{now.minute // 15:02d}"


async def _async_reconcile_sepay_transactions(lookback_hours: int = 24) -> dict[str, Any]:
    """Async core pulling recent SePay API v2 transactions to backfill missed webhooks."""
    async with async_session_factory() as session:
        repo = PaymentRepository(session)
        service = PaymentService(payment_repo=repo, settings_obj=settings)
        res = await service.reconcile_sepay_transactions(lookback_hours=lookback_hours)
        await session.commit()
        return res


@celery_app.task(
    name="app.worker.tasks.payment_tasks.reconcile_sepay_transactions",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
    autoretry_for=TRANSIENT_TASK_EXCEPTIONS,
    retry_backoff=True,
    retry_jitter=True,
    soft_time_limit=240,
    time_limit=300,
)
@idempotent_task(
    task_type="payment_reconciliation",
    key_extractor=_extract_reconcile_key,
)
def reconcile_sepay_transactions(
    self: Any = None,
    lookback_hours: int = 24,
    run_key: str | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Celery task pulling SePay API v2 transactions every 15 minutes to backfill missed webhooks."""
    return _run_async(lambda: _async_reconcile_sepay_transactions(lookback_hours=lookback_hours))

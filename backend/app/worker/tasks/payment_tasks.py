"""Celery worker task for scanning and retrying stale or failed payment webhook events (Section 3.1)."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Callable, Coroutine
from concurrent.futures import ThreadPoolExecutor
from typing import Any, TypeVar

from app.core.config import settings
from app.core.database import create_worker_session_factory

async_session_factory = create_worker_session_factory()
from app.repositories.payment_repo import PaymentRepository
from app.services.payment_service import PaymentService
from app.worker.celery_app import celery_app
from app.worker.idempotency import idempotent_task

logger = logging.getLogger("edusense.worker.payments")

T = TypeVar("T")


def _run_async(coro_fn: Callable[[], Coroutine[Any, Any, T]]) -> T:
    """Execute an async coroutine from a synchronous Celery task worker safely."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        with ThreadPoolExecutor(max_workers=1) as executor:
            return executor.submit(lambda: asyncio.run(coro_fn())).result()

    try:
        ev_loop = asyncio.get_event_loop()
        if ev_loop.is_closed():
            raise RuntimeError("Event loop is closed")
    except RuntimeError:
        ev_loop = asyncio.new_event_loop()
        asyncio.set_event_loop(ev_loop)

    return ev_loop.run_until_complete(coro_fn())


def _extract_payment_sweep_key(*args: Any, **kwargs: Any) -> str:
    """Extract or generate task idempotency key for payment webhook sweep."""
    if kwargs.get("run_key"):
        return str(kwargs["run_key"])
    for arg in args:
        if isinstance(arg, str) and (
            arg.startswith(("sweep_", "test_", "run_")) or len(arg) > 0
        ):
            return arg
    return f"payment_sweep_{uuid.uuid4().hex}"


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
                max_retried_count += 1
                continue

            # Otherwise, claim and reprocess using service.process_sepay_webhook
            try:
                res = await service.process_sepay_webhook(
                    payload=event.raw_payload,
                    auth_header=f"Apikey {settings.sepay_api_key}" if settings.sepay_api_key else None,
                    headers=event.filtered_headers,
                    received_at=event.created_at,
                )
                retried_count += 1
                logger.info(
                    "Retried webhook event %s result: status=%s, outcome=%s",
                    event.id,
                    res.status,
                    res.outcome,
                )
            except Exception as exc:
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
    return f"payment_reconcile_{uuid.uuid4().hex}"


async def _async_reconcile_sepay_transactions(lookback_hours: int = 24) -> dict[str, Any]:
    """Async core pulling recent SePay API v2 transactions to backfill missed webhooks."""
    async with async_session_factory() as session:
        repo = PaymentRepository(session)
        service = PaymentService(payment_repo=repo, settings_obj=settings)
        return await service.reconcile_sepay_transactions(lookback_hours=lookback_hours)


@celery_app.task(
    name="app.worker.tasks.payment_tasks.reconcile_sepay_transactions",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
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

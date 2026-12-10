"""Celery application configuration for EduSense background worker and scheduler."""

import logging

import httpx
from celery import Celery  # type: ignore
from celery.schedules import crontab  # type: ignore
from celery.signals import before_task_publish, task_postrun, task_prerun  # type: ignore
from redis.exceptions import RedisError
from sqlalchemy.exc import OperationalError

from app.core.config import settings
from app.core.logging import (
    CORRELATION_ID_HEADER,
    configure_structured_logging,
    correlation_id_ctx,
    get_correlation_id,
    set_correlation_id,
)

if settings.log_format.strip().lower() == "json":
    configure_structured_logging(service_name="edusense-worker")

logger = logging.getLogger("edusense.celery")
logger.info(
    "Celery application initialized (effective APP_ENV='%s', PAYMENTS_ENABLED=%s)",
    settings.app_env,
    settings.payments_enabled,
)

# Shared transient exception tuple for Celery autoretry_for (P3.4 [H15])
TRANSIENT_TASK_EXCEPTIONS: tuple[type[BaseException], ...] = (
    ConnectionError,
    TimeoutError,
    OSError,
    OperationalError,
    RedisError,
    httpx.TimeoutException,
    httpx.TransportError,
)

# Initialize Celery application for EduSense background tasks
celery_app = Celery(
    "edusense",
    broker=settings.redis_url,
    backend=settings.redis_url,
)

# Configure Celery settings adhering to Invariant 8 & 9
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=settings.celery_max_tasks_per_child,
    **(
        {"worker_max_memory_per_child": settings.celery_max_memory_per_child_kb}
        if settings.celery_max_memory_per_child_kb
        and settings.celery_max_memory_per_child_kb > 0
        else {}
    ),
    task_default_queue="default",
    task_track_started=True,
    task_soft_time_limit=1200,
    task_time_limit=1260,
    broker_connection_retry_on_startup=True,
    task_routes={
        "app.worker.tasks.document.*": {"queue": "documents"},
        "app.worker.tasks.document_tasks.*": {"queue": "documents"},
        "app.worker.tasks.summary.*": {"queue": "summaries"},
        "app.worker.tasks.summary_tasks.*": {"queue": "summaries"},
        "app.worker.tasks.email.*": {"queue": "emails"},
        "app.worker.tasks.email_tasks.*": {"queue": "emails"},
        "app.worker.tasks.reminder_tasks.*": {"queue": "emails"},
        "app.worker.tasks.subscription.*": {"queue": "subscriptions"},
        "app.worker.tasks.downgrade_task.*": {"queue": "subscriptions"},
        "app.worker.tasks.payment_tasks.*": {"queue": "subscriptions"},
        "app.worker.tasks.ollama.*": {"queue": "ollama"},
        "app.worker.tasks.ollama_tasks.*": {"queue": "ollama"},
        "app.worker.tasks.practice.*": {"queue": "default"},
        "app.worker.tasks.practice_tasks.*": {"queue": "default"},
        "app.worker.tasks.question_tasks.*": {"queue": "default"},
        "app.worker.tasks.plan_tasks.*": {"queue": "default"},
    },
    beat_schedule={
        "scan-stuck-document-tasks": {
            "task": "app.worker.tasks.document_tasks.scan_stuck_document_tasks",
            "schedule": crontab(minute="*/5"),  # R-01 Stuck-Task Requeue Scanner every 5 minutes
            "kwargs": {"limit": 50},
        },
        "scan-exam-reminders-daily": {
            "task": "app.worker.tasks.reminder_tasks.scan_upcoming_exam_reminders",
            "schedule": crontab(hour=8, minute=0),  # Run daily at 08:00 UTC
            "kwargs": {"days_ahead": 3},
        },
        "scan-study-plan-deadlines-daily": {
            "task": "app.worker.tasks.reminder_tasks.scan_upcoming_study_plan_reminders",
            "schedule": crontab(hour=8, minute=15),  # Deadline Scanner for study plans (§4.2.1)
            "kwargs": {"days_ahead": 2},
        },
        "scan-and-downgrade-expired-subscriptions-hourly": {
            "task": "app.worker.tasks.downgrade_task.scan_and_downgrade_expired_subscriptions",
            "schedule": crontab(minute=30),  # Run every hour at minute 30
            "kwargs": {"limit": 100},
        },
        "scan-and-retry-stale-payment-webhooks-every-5-minutes": {
            "task": "app.worker.tasks.payment_tasks.scan_and_retry_webhook_events",
            "schedule": crontab(minute="*/5"),  # Run every 5 minutes (Section 3.1)
            "kwargs": {"limit": 50},
        },
        "reconcile-sepay-transactions-every-15-minutes": {
            "task": "app.worker.tasks.payment_tasks.reconcile_sepay_transactions",
            "schedule": crontab(minute="*/15"),  # Backfill missed webhooks via SePay API v2
            "kwargs": {"lookback_hours": 24},
        },
    },
)


@before_task_publish.connect
def _propagate_correlation_id_on_publish(headers: dict | None = None, **_kwargs: object) -> None:
    """Attach active X-Correlation-ID to outbound Celery task headers."""
    if headers is None:
        return
    cid = get_correlation_id()
    if cid and CORRELATION_ID_HEADER not in headers:
        headers[CORRELATION_ID_HEADER] = cid


@task_prerun.connect
def _restore_correlation_id_on_prerun(task: object = None, **_kwargs: object) -> None:
    """Restore X-Correlation-ID from Celery request headers into worker logging context."""
    req = getattr(task, "request", None)
    req_headers = getattr(req, "headers", None) or {}
    incoming = req_headers.get(CORRELATION_ID_HEADER) if isinstance(req_headers, dict) else None
    set_correlation_id(str(incoming) if incoming else None)


@task_postrun.connect
def _clear_correlation_id_on_postrun(**_kwargs: object) -> None:
    """Clear worker correlation context after task finishes."""
    correlation_id_ctx.set("")

# Register worker child process event-loop lifecycle signals (P3.2)
import app.worker.async_runner  # noqa: F401

# Auto-discover tasks in the worker package
celery_app.autodiscover_tasks(["app.worker", "app.worker.tasks"])

# Explicitly import all task definitions
import app.worker.tasks  # noqa: F401

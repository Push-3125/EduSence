"""Celery background worker task for outbound SMTP email delivery (queue='emails').

Replaces in-process ThreadPoolExecutor in API Backend so only Background Worker
connects to SMTP (§4.2.1, §4.3.3.1, §4.5).
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from app.core.config import settings
from app.core.database import create_worker_session_factory
from app.repositories.notification_repo import NotificationRepository
from app.services.email_service import EmailService
from app.worker.celery_app import celery_app
from app.worker.idempotency import idempotent_task

logger = logging.getLogger("edusense.worker.email_tasks")

async_session_factory = create_worker_session_factory()

_PLACEHOLDER_SMTP_USERS = {"your-email@gmail.com"}
_PLACEHOLDER_SMTP_PASSWORDS = {"your-google-app-password"}


def _build_email_dedup_key(
    *args: Any,
    to_email: str | None = None,
    subject: str | None = None,
    deduplication_key: str | None = None,
    **_kwargs: Any,
) -> str:
    if deduplication_key:
        return deduplication_key
    # Celery `bind=True` passes the Task instance as args[0]; skip non-string bound self.
    str_args = [a for a in args if isinstance(a, str)]
    resolved_to = to_email if to_email is not None else (str_args[0] if len(str_args) > 0 else "")
    resolved_subject = subject if subject is not None else (str_args[1] if len(str_args) > 1 else "")
    digest = hashlib.sha256(
        f"{resolved_to.strip().lower()}:{resolved_subject}".encode("utf-8")
    ).hexdigest()[:16]
    return f"email:{digest}:{datetime.now(UTC).strftime('%Y%m%d%H%M')}"


def _is_smtp_unconfigured() -> bool:
    """Detect missing or placeholder SMTP settings so unconfigured dev workers fail fast."""
    if settings.app_env == "test":
        return False
    user = (settings.smtp_user or "").strip()
    pwd = (settings.smtp_password or "").strip()
    if user.lower() in _PLACEHOLDER_SMTP_USERS or pwd in _PLACEHOLDER_SMTP_PASSWORDS:
        return True
    is_local_default = (
        not user
        and not pwd
        and settings.smtp_host.strip().lower() in ("", "localhost", "127.0.0.1")
        and settings.smtp_port == 587
    )
    return is_local_default


async def _record_email_notification(
    *,
    user_id: str | None,
    notification_type: str | None,
    category: str | None,
    subject: str,
    body_text: str,
    deduplication_key: str | None,
    succeeded: bool,
) -> None:
    if not user_id:
        return
    try:
        uid = uuid.UUID(str(user_id))
        async with async_session_factory() as session:
            repo = NotificationRepository(session)
            await repo.create(
                user_id=uid,
                notification_type=notification_type or "transactional_email",
                category=category or "ai",
                title=subject[:255],
                content=body_text[:2000],
                channel="email",
                deduplication_key=deduplication_key,
                status="sent" if succeeded else "failed",
                sent_at=datetime.now(UTC) if succeeded else None,
            )
            await session.commit()
    except Exception as exc:
        logger.warning("Unable to persist email delivery status in notifications: %s", exc)


@celery_app.task(
    name="app.worker.tasks.email_tasks.send_email_task",
    queue="emails",
    bind=True,
    max_retries=3,
    default_retry_delay=30,
)
@idempotent_task(
    key_param=_build_email_dedup_key,
    task_name="email.send",
    ttl_seconds=3600,
)
def send_email_task(
    self: Any,
    to_email: str,
    subject: str,
    body_text: str,
    body_html: str | None = None,
    user_id: str | None = None,
    notification_type: str | None = None,
    category: str | None = None,
    deduplication_key: str | None = None,
) -> dict[str, Any]:
    """Deliver transactional email over SMTP inside the dedicated `emails` Celery worker."""
    if _is_smtp_unconfigured():
        logger.warning(
            "Skipping email to %s ('%s'): SMTP credentials missing or set to .env.example placeholders.",
            to_email,
            subject,
        )
        return {"status": "skipped", "reason": "smtp_not_configured", "to_email": to_email}

    svc = EmailService(test_mode=False)
    sent = svc.send_email(
        to_email=to_email,
        subject=subject,
        body_text=body_text,
        body_html=body_html,
    )

    if not sent:
        retries = int(getattr(self.request, "retries", 0) or 0)
        if retries < self.max_retries:
            countdown = 30 * (2**retries)
            raise self.retry(countdown=countdown)

    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            raise RuntimeError("Event loop is closed")
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    loop.run_until_complete(
        _record_email_notification(
            user_id=user_id,
            notification_type=notification_type,
            category=category,
            subject=subject,
            body_text=body_text,
            deduplication_key=deduplication_key,
            succeeded=sent,
        )
    )
    return {"status": "sent" if sent else "failed", "to_email": to_email}


__all__ = ["send_email_task"]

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

from app.core.database import async_session_factory
from app.repositories.notification_repo import NotificationRepository
from app.services.email_service import EmailService
from app.worker.celery_app import celery_app
from app.worker.idempotency import idempotent_task

logger = logging.getLogger("edusense.worker.email_tasks")


def _build_email_dedup_key(
    to_email: str,
    subject: str,
    deduplication_key: str | None = None,
    **_kwargs: Any,
) -> str:
    if deduplication_key:
        return deduplication_key
    digest = hashlib.sha256(f"{to_email.strip().lower()}:{subject}".encode("utf-8")).hexdigest()[:16]
    return f"email:{digest}:{datetime.now(UTC).strftime('%Y%m%d%H%M')}"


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

"""Notification repository and SQLAlchemy model for in-app and email notifications."""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.notification import Notification


class NotificationRepository:
    """Repository handling database operations for Notification model."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        user_id: uuid.UUID,
        notification_type: str,
        category: str,
        title: str,
        content: str,
        channel: str = "in_app",
        deduplication_key: str | None = None,
        target_url: str | None = None,
        scheduled_at: datetime | None = None,
        sent_at: datetime | None = None,
        status: str = "pending",
    ) -> Notification:
        """Create and persist a new notification record."""
        notification = Notification(
            user_id=user_id,
            notification_type=notification_type,
            category=category,
            title=title.strip(),
            content=content.strip(),
            channel=channel,
            deduplication_key=deduplication_key,
            target_url=target_url.strip() if target_url else None,
            scheduled_at=scheduled_at,
            sent_at=sent_at,
            status=status,
            is_read=False,
            read_at=None,
        )
        self.session.add(notification)
        await self.session.flush()
        return notification

    async def list_existing_dedup_keys(
        self,
        *,
        channel: str,
        deduplication_keys: list[str],
    ) -> set[tuple[uuid.UUID, str]]:
        """Batch-fetch existing (user_id, deduplication_key) pairs in a single IN query (P3.6)."""
        if not deduplication_keys:
            return set()
        if not hasattr(self, "session") or self.session is None:
            # In-memory test subclass fallback
            notifications = getattr(self, "notifications", [])
            key_set = set(deduplication_keys)
            return {
                (n.user_id, str(n.deduplication_key))
                for n in notifications
                if getattr(n, "channel", None) == channel
                and getattr(n, "deduplication_key", None) in key_set
            }
        stmt = select(Notification.user_id, Notification.deduplication_key).where(
            Notification.channel == channel,
            Notification.deduplication_key.in_(deduplication_keys),
        )
        rows = (await self.session.execute(stmt)).all()
        return {(row[0], str(row[1])) for row in rows if row[1] is not None}

    async def exists_by_dedup_key(
        self,
        user_id: uuid.UUID,
        channel: str,
        deduplication_key: str,
    ) -> bool:
        """Check whether a notification with the deduplication key already exists for user and channel."""
        stmt = (
            select(func.count(Notification.id))
            .where(
                Notification.user_id == user_id,
                Notification.channel == channel,
                Notification.deduplication_key == deduplication_key,
            )
        )
        result = await self.session.execute(stmt)
        return (result.scalar() or 0) > 0

    async def get_by_dedup_key(
        self,
        user_id: uuid.UUID,
        channel: str,
        deduplication_key: str,
    ) -> Notification | None:
        """Retrieve an existing notification by deduplication key."""
        stmt = (
            select(Notification)
            .where(
                Notification.user_id == user_id,
                Notification.channel == channel,
                Notification.deduplication_key == deduplication_key,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_id(
        self,
        user_id: uuid.UUID,
        notification_id: uuid.UUID,
    ) -> Notification | None:
        """Retrieve a notification by ID with ownership verification."""
        stmt = select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == user_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_user(
        self,
        user_id: uuid.UUID,
        is_read: bool | None = None,
        category: str | None = None,
        channel: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[list[Notification], int]:
        """Fetch paginated notifications for a given user."""
        filters = [Notification.user_id == user_id]
        if is_read is not None:
            filters.append(Notification.is_read == is_read)
        if category is not None:
            filters.append(Notification.category == category)
        if channel is not None:
            filters.append(Notification.channel == channel)

        count_stmt = select(func.count(Notification.id)).where(*filters)
        stmt = (
            select(Notification)
            .where(*filters)
            .order_by(Notification.created_at.desc())
            .offset(skip)
            .limit(limit)
        )

        total_res = await self.session.execute(count_stmt)
        total = total_res.scalar() or 0

        result = await self.session.execute(stmt)
        return list(result.scalars().all()), total

    async def mark_as_read(
        self,
        user_id: uuid.UUID,
        notification_id: uuid.UUID,
    ) -> Notification | None:
        """Mark a notification as read with ownership verification."""
        stmt = (
            select(Notification)
            .where(
                Notification.id == notification_id,
                Notification.user_id == user_id,
            )
        )
        result = await self.session.execute(stmt)
        notification = result.scalar_one_or_none()
        if not notification:
            return None

        if not notification.is_read:
            now = datetime.now(UTC)
            notification.is_read = True
            notification.read_at = now
            notification.updated_at = now
            await self.session.flush()

        return notification

    async def mark_all_as_read(self, user_id: uuid.UUID) -> int:
        """Mark all unread notifications as read for a given user.

        Returns count of notifications updated.
        """
        now = datetime.now(UTC)
        stmt = (
            update(Notification)
            .where(
                Notification.user_id == user_id,
                Notification.is_read.is_(False),
            )
            .values(
                is_read=True,
                read_at=now,
                updated_at=now,
            )
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return int(getattr(result, "rowcount", 0) or 0)

    async def count_unread(self, user_id: uuid.UUID) -> int:
        """Count unread notifications for a given user."""
        stmt = (
            select(func.count(Notification.id))
            .where(
                Notification.user_id == user_id,
                Notification.is_read.is_(False),
            )
        )
        result = await self.session.execute(stmt)
        return int(result.scalar() or 0)

    async def delete_notification(
        self,
        user_id: uuid.UUID,
        notification_id: uuid.UUID,
    ) -> bool:
        """Delete a notification owned by the given user.

        Returns True if deleted, False if not found or unauthorized.
        """
        stmt = select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == user_id,
        )
        result = await self.session.execute(stmt)
        notification = result.scalar_one_or_none()
        if not notification:
            return False

        await self.session.delete(notification)
        await self.session.flush()
        return True


def get_notification_repo(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> NotificationRepository:
    """FastAPI dependency provider for NotificationRepository."""
    return NotificationRepository(session)


__all__ = [
    "Notification",
    "NotificationRepository",
    "get_notification_repo",
]

"""Pydantic request and response schemas for notifications API."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class NotificationData(BaseModel):
    """Data payload representing a single notification."""

    id: uuid.UUID
    user_id: uuid.UUID
    notification_type: str
    category: str
    title: str
    content: str
    channel: str
    target_url: str | None = None
    is_read: bool
    created_at: datetime


class NotificationResponse(BaseModel):
    """Standardized API single notification response envelope."""

    success: bool = True
    data: NotificationData
    message: str = "Notification operation successful."


class NotificationListData(BaseModel):
    """Data payload for paginated notification listing."""

    items: list[NotificationData]
    total: int
    skip: int
    limit: int


class NotificationListResponse(BaseModel):
    """Standardized API list response envelope for notifications."""

    success: bool = True
    data: NotificationListData
    message: str = "Notifications retrieved successfully."


class UnreadCountData(BaseModel):
    """Data payload representing count of unread notifications."""

    unread_count: int = Field(..., ge=0, description="Total count of unread notifications")


class UnreadCountResponse(BaseModel):
    """Standardized API response envelope for unread notification count badge."""

    success: bool = True
    data: UnreadCountData
    message: str = "Unread notifications count retrieved successfully."


class MarkAllReadData(BaseModel):
    """Data payload for bulk mark-all-read action."""

    updated_count: int = Field(..., ge=0, description="Count of notifications marked as read")


class MarkAllReadResponse(BaseModel):
    """Standardized API response envelope for bulk mark-all-as-read action."""

    success: bool = True
    data: MarkAllReadData
    message: str = "All notifications marked as read."


class NotificationActionResponse(BaseModel):
    """Standardized API response envelope for simple notification mutations."""

    success: bool = True
    message: str


__all__ = [
    "NotificationData",
    "NotificationResponse",
    "NotificationListData",
    "NotificationListResponse",
    "UnreadCountData",
    "UnreadCountResponse",
    "MarkAllReadData",
    "MarkAllReadResponse",
    "NotificationActionResponse",
]

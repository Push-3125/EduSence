"""Pydantic request and response schemas for subscriptions API."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel


class SubscriptionData(BaseModel):
    """Payload representing subscription details and entitlement."""

    id: uuid.UUID | None = None
    plan_code: str
    plan_name: str
    status: str
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_active: bool
    days_remaining: int = 0


class SubscriptionResponse(BaseModel):
    """Standardized response envelope for single subscription plan."""

    success: bool = True
    data: SubscriptionData
    message: str = "Subscription retrieved successfully."


class SubscriptionHistoryResponse(BaseModel):
    """Standardized response envelope for subscription history listing."""

    success: bool = True
    data: list[SubscriptionData]
    message: str = "Subscription history retrieved successfully."


class FeatureQuotaData(BaseModel):
    """Quota usage snapshot for a specific AI feature."""

    feature: str
    limit: int
    used: int
    remaining: int
    reset_at: datetime
    is_warning: bool
    can_proceed: bool


class QuotaStatusData(BaseModel):
    """Combined global and per-feature AI quota status payload."""

    plan_code: str
    limit: int
    used: int
    remaining: int
    reset_at: datetime
    is_warning: bool
    can_proceed: bool
    question_gen: FeatureQuotaData
    features: dict[str, FeatureQuotaData]


class QuotaStatusResponse(BaseModel):
    """Standardized response envelope for student AI quota status."""

    success: bool = True
    data: QuotaStatusData
    message: str = "AI quota status retrieved successfully."


class PublicPlanData(BaseModel):
    """Public pricing & entitlement catalog item for Free / Pro."""

    code: str
    name: str
    price_vnd: int
    duration_days: int | None = None
    is_active: bool = True
    request_limit_per_day: int
    token_limit_per_day: int
    question_gen_limit_per_day: int
    max_file_mb: int
    max_pages: int
    max_courses: int | None = None
    features: dict[str, Any] = {}


class PublicPlansResponse(BaseModel):
    """Standardized response envelope for public subscription plan catalog."""

    success: bool = True
    data: list[PublicPlanData]
    message: str = "Subscription plans retrieved successfully."


__all__ = [
    "SubscriptionData",
    "SubscriptionResponse",
    "SubscriptionHistoryResponse",
    "FeatureQuotaData",
    "QuotaStatusData",
    "QuotaStatusResponse",
    "PublicPlanData",
    "PublicPlansResponse",
]

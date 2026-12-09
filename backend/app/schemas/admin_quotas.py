"""Pydantic request and response schemas for admin_quotas API."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class QuotaPolicyData(BaseModel):
    """Quota policy response representation."""

    id: uuid.UUID
    plan_id: uuid.UUID
    plan_code: str
    plan_name: str
    request_limit_per_day: int
    token_limit_per_day: int | None = None
    warning_threshold_percent: int
    updated_by: uuid.UUID | None = None
    updater_email: str | None = None
    created_at: datetime
    updated_at: datetime


class UpdateQuotaPolicyRequest(BaseModel):
    """Payload schema for modifying plan-level daily AI quotas."""

    request_limit_per_day: int = Field(
        ...,
        ge=0,
        description="Daily request limit ceiling for users on this plan (must be >= 0)",
    )
    token_limit_per_day: int | None = Field(
        default=None,
        ge=0,
        description="Optional daily token limit ceiling for users on this plan (must be >= 0 or None)",
    )
    warning_threshold_percent: int = Field(
        default=80,
        ge=1,
        le=100,
        description="Warning threshold percentage triggering approaching-limit flag (1..100)",
    )


class QuotaPolicyListResponse(BaseModel):
    """Standard envelope for list of quota policies."""

    success: bool = True
    data: list[QuotaPolicyData]
    message: str = "Quota policies retrieved successfully."


class QuotaPolicySingleResponse(BaseModel):
    """Standard envelope for single updated quota policy."""

    success: bool = True
    data: QuotaPolicyData
    message: str = "Quota policy updated successfully."


class FeatureAnalyticsData(BaseModel):
    """Aggregated usage metrics by AI feature."""

    feature: str
    total_requests: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_cost: float
    average_latency_ms: float


class ModelAnalyticsData(BaseModel):
    """Aggregated usage metrics by AI model."""

    model_name: str
    total_requests: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_cost: float


class StatusAnalyticsData(BaseModel):
    """Aggregated request counts by outcome status."""

    request_status: str
    total_requests: int


class AIAnalyticsData(BaseModel):
    """Aggregated AI system analytics and breakdowns."""

    total_requests: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_cost: float
    average_latency_ms: float
    by_feature: list[FeatureAnalyticsData]
    by_model: list[ModelAnalyticsData]
    by_status: list[StatusAnalyticsData]


class AIAnalyticsResponse(BaseModel):
    """Standard envelope for AI analytics metrics."""

    success: bool = True
    data: AIAnalyticsData
    meta: dict[str, Any] | None = None
    message: str = "AI usage analytics retrieved successfully."


class TopUserItemData(BaseModel):
    """Top AI consuming user item."""

    user_id: uuid.UUID
    email: str
    full_name: str
    total_requests: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_cost: float


class TopUsersResponse(BaseModel):
    """Standard envelope for top AI consumers."""

    success: bool = True
    data: list[TopUserItemData]
    meta: dict[str, Any] | None = None
    message: str = "Top AI consumers retrieved successfully."


class AITelemetryLogData(BaseModel):
    """Raw AI telemetry log record."""

    id: uuid.UUID
    user_id: uuid.UUID
    conversation_id: uuid.UUID | None = None
    message_id: uuid.UUID | None = None
    feature: str
    provider: str
    model_name: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_cost: float
    latency_ms: int | None = None
    request_status: str
    error_message: str | None = None
    created_at: datetime


class PaginationMeta(BaseModel):
    """Pagination metadata block."""

    page: int
    page_size: int
    total_count: int
    total_pages: int


class AITelemetryLogsResponse(BaseModel):
    """Standard envelope for paginated telemetry logs."""

    success: bool = True
    data: list[AITelemetryLogData]
    meta: PaginationMeta
    message: str = "AI telemetry logs retrieved successfully."


__all__ = [
    "QuotaPolicyData",
    "UpdateQuotaPolicyRequest",
    "QuotaPolicyListResponse",
    "QuotaPolicySingleResponse",
    "FeatureAnalyticsData",
    "ModelAnalyticsData",
    "StatusAnalyticsData",
    "AIAnalyticsData",
    "AIAnalyticsResponse",
    "TopUserItemData",
    "TopUsersResponse",
    "AITelemetryLogData",
    "PaginationMeta",
    "AITelemetryLogsResponse",
]

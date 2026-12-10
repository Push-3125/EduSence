"""Pydantic request and response schemas for usage API (P6.1 [H18])."""

from __future__ import annotations

from pydantic import BaseModel, Field


class FeatureUsageItemDTO(BaseModel):
    feature: str
    total_requests: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_cost: float = 0.0


class ProviderUsageItemDTO(BaseModel):
    provider: str
    total_requests: int = 0
    total_tokens: int = 0
    estimated_cost: float = 0.0


class UserUsageSummaryDTO(BaseModel):
    window_days: int = 30
    total_requests: int = 0
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    total_tokens: int = 0
    estimated_cost: float = 0.0
    daily_tokens_used: int = 0
    daily_token_budget: int = 15000
    by_feature: list[FeatureUsageItemDTO] = Field(default_factory=list)
    by_provider: list[ProviderUsageItemDTO] = Field(default_factory=list)


class UsageSummaryResponse(BaseModel):
    success: bool = True
    data: UserUsageSummaryDTO
    message: str = "Usage summary retrieved successfully."


__all__ = [
    "FeatureUsageItemDTO",
    "ProviderUsageItemDTO",
    "UsageSummaryResponse",
    "UserUsageSummaryDTO",
]

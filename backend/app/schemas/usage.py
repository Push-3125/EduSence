"""Pydantic request and response schemas for usage API."""

from __future__ import annotations

from pydantic import BaseModel

from app.services.usage_service import UserUsageSummaryDTO


class UsageSummaryResponse(BaseModel):
    success: bool = True
    data: UserUsageSummaryDTO
    message: str = "Usage summary retrieved successfully."


__all__ = [
    "UsageSummaryResponse",
]

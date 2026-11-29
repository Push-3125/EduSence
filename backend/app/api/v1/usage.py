"""User AI Token & Cost Usage Summary API Router (YC 3).

Adheres strictly to:
- Invariant 2: Thin router; delegates all logic to UsageService (never imports repositories).
- Invariant 6: Strictly scoped to authenticated current_user.id.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.core.security import get_current_active_user
from app.services.auth_service import UserDTO
from app.services.usage_service import (
    UsageService,
    UserUsageSummaryDTO,
    get_usage_service,
)

router = APIRouter(prefix="/api/v1/usage", tags=["usage"])


class UsageSummaryResponse(BaseModel):
    success: bool = True
    data: UserUsageSummaryDTO
    message: str = "Usage summary retrieved successfully."


@router.get(
    "/summary",
    response_model=UsageSummaryResponse,
    summary="Get authenticated user's AI token consumption and cost breakdown (YC 3)",
)
async def get_usage_summary(
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    usage_service: Annotated[UsageService, Depends(get_usage_service)],
    days: int = Query(default=30, ge=1, le=365, description="Lookback window in days"),
) -> UsageSummaryResponse:
    """Return total tokens, daily budget progress, and cost breakdown by feature and provider."""
    plan_code = (
        getattr(current_user, "current_plan_code", None)
        or getattr(current_user, "plan_code", None)
        or "free"
    )
    summary = await usage_service.get_user_usage_summary(
        user_id=current_user.id,
        plan_code=plan_code,
        days=days,
    )
    return UsageSummaryResponse(
        success=True,
        data=summary,
        message="Usage summary retrieved successfully.",
    )

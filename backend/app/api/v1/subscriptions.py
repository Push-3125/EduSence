"""Subscriptions REST API router for plan details, history, and cancellation (TASK-M6-02)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.security import get_current_active_user
from app.schemas.subscriptions import (
    FeatureQuotaData,
    PublicPlanData,
    PublicPlansResponse,
    QuotaStatusData,
    QuotaStatusResponse,
    SubscriptionData,
    SubscriptionHistoryResponse,
    SubscriptionResponse,
)
from app.services.auth_service import UserDTO
from app.services.quota_service import (
    AIQuotaService,
    QuotaServiceUnavailableError,
    get_quota_service,
)
from app.services.subscription_service import (
    NoActiveSubscriptionError,
    SubscriptionService,
    get_subscription_service,
)

router = APIRouter(prefix="/api/v1/subscriptions", tags=["subscriptions"])


# ---------------------------------------------------------------------------
# Request & Response Schemas
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Router Endpoints
# ---------------------------------------------------------------------------


@router.get(
    "/plans",
    response_model=PublicPlansResponse,
    status_code=status.HTTP_200_OK,
    summary="List public subscription plans with live pricing, quotas, and entitlements",
)
async def list_public_plans(
    service: Annotated[SubscriptionService, Depends(get_subscription_service)],
) -> PublicPlansResponse:
    """Public endpoint returning active plans (Free, Pro) directly from DB policies & settings."""
    plans = await service.list_public_plans()
    return PublicPlansResponse(
        data=[
            PublicPlanData(
                code=p.code,
                name=p.name,
                price_vnd=p.price_vnd,
                duration_days=p.duration_days,
                is_active=p.is_active,
                request_limit_per_day=p.request_limit_per_day,
                token_limit_per_day=p.token_limit_per_day,
                question_gen_limit_per_day=p.question_gen_limit_per_day,
                max_file_mb=p.max_file_mb,
                max_pages=p.max_pages,
                max_courses=p.max_courses,
                features=p.features,
            )
            for p in plans
        ],
        message="Subscription plans retrieved successfully.",
    )


@router.get(
    "/current",
    response_model=SubscriptionResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current active plan and subscription",
)
async def get_current_subscription(
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    service: Annotated[SubscriptionService, Depends(get_subscription_service)],
) -> SubscriptionResponse:
    """Retrieve student's current active plan and subscription details."""
    dto = await service.get_current_subscription(user_id=current_user.id)
    return SubscriptionResponse(
        data=SubscriptionData(
            id=dto.id,
            plan_code=dto.plan_code,
            plan_name=dto.plan_name,
            status=dto.status,
            starts_at=dto.starts_at,
            ends_at=dto.ends_at,
            is_active=dto.is_active,
            days_remaining=dto.days_remaining,
        ),
        message="Current subscription retrieved successfully.",
    )


@router.get(
    "/history",
    response_model=SubscriptionHistoryResponse,
    status_code=status.HTTP_200_OK,
    summary="List past subscription history",
)
async def list_subscription_history(
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    service: Annotated[SubscriptionService, Depends(get_subscription_service)],
) -> SubscriptionHistoryResponse:
    """List subscription history for authenticated user ordered by created_at DESC."""
    history_dtos = await service.list_subscription_history(user_id=current_user.id)
    return SubscriptionHistoryResponse(
        data=[
            SubscriptionData(
                id=dto.id,
                plan_code=dto.plan_code,
                plan_name=dto.plan_name,
                status=dto.status,
                starts_at=dto.starts_at,
                ends_at=dto.ends_at,
                is_active=dto.is_active,
                days_remaining=dto.days_remaining,
            )
            for dto in history_dtos
        ],
        message="Subscription history retrieved successfully.",
    )


@router.post(
    "/cancel",
    response_model=SubscriptionResponse,
    status_code=status.HTTP_200_OK,
    summary="Cancel active subscription",
)
async def cancel_subscription(
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    service: Annotated[SubscriptionService, Depends(get_subscription_service)],
) -> SubscriptionResponse:
    """Cancel student's active subscription and downgrade current plan to 'free'."""
    try:
        dto = await service.cancel_subscription(user_id=current_user.id)
    except NoActiveSubscriptionError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from e

    return SubscriptionResponse(
        data=SubscriptionData(
            id=dto.id,
            plan_code=dto.plan_code,
            plan_name=dto.plan_name,
            status=dto.status,
            starts_at=dto.starts_at,
            ends_at=dto.ends_at,
            is_active=dto.is_active,
            days_remaining=dto.days_remaining,
        ),
        message="Subscription cancelled successfully. Plan downgraded to free.",
    )


@router.get(
    "/quota",
    response_model=QuotaStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Get daily AI quota and feature limits status",
)
async def get_quota_status(
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    quota_service: Annotated[AIQuotaService, Depends(get_quota_service)],
) -> QuotaStatusResponse:
    """Retrieve student's global daily AI quota and per-feature question generation quota."""
    plan_code = current_user.current_plan_code or "free"
    try:
        global_status = await quota_service.check_quota(
            user_id=current_user.id,
            plan_code=plan_code,
        )
        question_gen_status = await quota_service.check_quota(
            user_id=current_user.id,
            plan_code=plan_code,
            feature="question_gen",
        )
    except QuotaServiceUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Quota service temporarily unavailable (fail-closed).",
        ) from exc

    qgen_data = FeatureQuotaData(
        feature="question_gen",
        limit=question_gen_status.limit,
        used=question_gen_status.used,
        remaining=question_gen_status.remaining,
        reset_at=question_gen_status.reset_at,
        is_warning=question_gen_status.is_warning,
        can_proceed=question_gen_status.can_proceed,
    )

    return QuotaStatusResponse(
        data=QuotaStatusData(
            plan_code=global_status.plan_code,
            limit=global_status.limit,
            used=global_status.used,
            remaining=global_status.remaining,
            reset_at=global_status.reset_at,
            is_warning=global_status.is_warning,
            can_proceed=global_status.can_proceed,
            question_gen=qgen_data,
            features={"question_gen": qgen_data},
        ),
        message="AI quota status retrieved successfully.",
    )

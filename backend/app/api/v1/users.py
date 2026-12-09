"""User profile and student information API router (US 2.4)."""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.security import get_current_active_user
from app.schemas.users import (
    AIDataConsentData,
    AIDataConsentRequest,
    AIDataConsentResponse,
    ProfileData,
    ProfileResponse,
    UpdateProfileRequest,
)
from app.services.auth_service import UserDTO
from app.services.user_service import (
    NotFoundError,
    ProfileValidationError,
    UserService,
    UserServiceError,
    get_user_service,
)

router = APIRouter(prefix="/api/v1/users", tags=["users"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------


async def _process_profile_update(
    payload: UpdateProfileRequest,
    user_id: uuid.UUID,
    user_service: UserService,
    success_message: str,
) -> ProfileResponse:
    """Helper to apply profile update payload and construct response envelope."""
    update_data = payload.model_dump(exclude_unset=True)
    try:
        dto = await user_service.update_profile(user_id, **update_data)
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except ProfileValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except UserServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    return ProfileResponse(
        success=True,
        data=ProfileData(
            id=dto.id,
            user_id=dto.user_id,
            email=dto.email,
            full_name=dto.full_name,
            display_name=dto.display_name,
            avatar_url=dto.avatar_url,
            phone_number=dto.phone_number,
            university=dto.university,
            major=dto.major,
            academic_year=dto.academic_year,
            created_at=dto.created_at or datetime.now(UTC),
            updated_at=dto.updated_at or datetime.now(UTC),
        ),
        message=success_message,
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get(
    "/me",
    status_code=status.HTTP_200_OK,
    response_model=ProfileResponse,
    summary="Get current user profile",
    description="Retrieve the authenticated student's full profile and university information.",
)
@router.get(
    "/profile/me",
    status_code=status.HTTP_200_OK,
    response_model=ProfileResponse,
    deprecated=True,
    include_in_schema=False,
)
async def get_my_profile(
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    user_service: Annotated[UserService, Depends(get_user_service)],
) -> ProfileResponse:
    """Fetch profile data for the authenticated student."""
    try:
        dto = await user_service.get_profile(current_user.id)
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except UserServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    return ProfileResponse(
        success=True,
        data=ProfileData(
            id=dto.id,
            user_id=dto.user_id,
            email=dto.email,
            full_name=dto.full_name,
            display_name=dto.display_name,
            avatar_url=dto.avatar_url,
            phone_number=dto.phone_number,
            university=dto.university,
            major=dto.major,
            academic_year=dto.academic_year,
            created_at=dto.created_at or datetime.now(UTC),
            updated_at=dto.updated_at or datetime.now(UTC),
        ),
        message="User profile retrieved successfully.",
    )


@router.put(
    "/me",
    status_code=status.HTTP_200_OK,
    response_model=ProfileResponse,
    summary="Update current user profile",
    description="Full update of authenticated student's profile information.",
)
@router.put(
    "/profile/me",
    status_code=status.HTTP_200_OK,
    response_model=ProfileResponse,
    deprecated=True,
    include_in_schema=False,
)
async def update_my_profile_put(
    payload: UpdateProfileRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    user_service: Annotated[UserService, Depends(get_user_service)],
) -> ProfileResponse:
    """Full update of current user profile."""
    return await _process_profile_update(
        payload=payload,
        user_id=current_user.id,
        user_service=user_service,
        success_message="User profile updated successfully.",
    )


@router.patch(
    "/me",
    status_code=status.HTTP_200_OK,
    response_model=ProfileResponse,
    summary="Partial update current user profile",
    description="Partial update of authenticated student's profile information.",
)
@router.patch(
    "/profile/me",
    status_code=status.HTTP_200_OK,
    response_model=ProfileResponse,
    deprecated=True,
    include_in_schema=False,
)
async def update_my_profile_patch(
    payload: UpdateProfileRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    user_service: Annotated[UserService, Depends(get_user_service)],
) -> ProfileResponse:
    """Partial update of current user profile."""
    return await _process_profile_update(
        payload=payload,
        user_id=current_user.id,
        user_service=user_service,
        success_message="User profile updated successfully.",
    )


@router.get(
    "/me/ai-consent",
    status_code=status.HTTP_200_OK,
    response_model=AIDataConsentResponse,
    summary="Get student AI document processing consent status",
)
async def get_my_ai_consent(
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    user_service: Annotated[UserService, Depends(get_user_service)],
) -> AIDataConsentResponse:
    """Return whether the student has granted AI data processing consent."""
    try:
        consented, accepted_at = await user_service.get_ai_data_consent(current_user.id)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return AIDataConsentResponse(
        success=True,
        data=AIDataConsentData(
            user_id=current_user.id,
            ai_data_consent=consented,
            ai_consent_accepted_at=accepted_at,
        ),
        message="AI data consent status retrieved successfully.",
    )


@router.post(
    "/me/ai-consent",
    status_code=status.HTTP_200_OK,
    response_model=AIDataConsentResponse,
    summary="Record student AI document processing consent",
)
async def update_my_ai_consent(
    payload: AIDataConsentRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    user_service: Annotated[UserService, Depends(get_user_service)],
) -> AIDataConsentResponse:
    """Record or revoke student AI document processing consent."""
    try:
        consented, accepted_at = await user_service.set_ai_data_consent(
            user_id=current_user.id,
            consent=payload.ai_data_consent,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return AIDataConsentResponse(
        success=True,
        data=AIDataConsentData(
            user_id=current_user.id,
            ai_data_consent=consented,
            ai_consent_accepted_at=accepted_at,
        ),
        message="AI data consent updated successfully.",
    )

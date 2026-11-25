"""Course Learning Outcomes (CLO) API router (YC 5).

Adheres strictly to EduSense Invariants:
- Thin router layer: delegates all domain logic to CLOService; never imports repositories.
- Explicit auth dependency on every endpoint.
- Strict tenant isolation via authenticated user_id.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.security import get_current_active_user
from app.providers.gemini_adapter import (
    GeminiCircuitOpenError,
    GeminiRateLimitError,
    GeminiTimeoutError,
)
from app.services.auth_service import UserDTO
from app.services.clo_service import (
    CLOChapterNotFoundError,
    CLOConflictError,
    CLOCourseNotFoundError,
    CLONotFoundError,
    CLOService,
    CLOValidationError,
    CourseCLODTO,
    CourseCLOListDTO,
    SyllabusDocumentNotFoundError,
    get_clo_service,
)
from app.services.quota_service import (
    QuotaExceededError,
    QuotaServiceUnavailableError,
)

router = APIRouter(prefix="/api/v1/courses", tags=["courses"])


# ---------------------------------------------------------------------------
# Request & Response Schemas
# ---------------------------------------------------------------------------


class CLOCreateRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=50, description="CLO code (e.g. CLO1)")
    description: str = Field(..., min_length=1, description="Learning outcome statement")
    chapter_ids: list[uuid.UUID] | None = Field(
        default=None, description="Optional chapter UUIDs to map to this CLO"
    )


class CLOUpdateRequest(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=50)
    description: str | None = Field(default=None, min_length=1)
    chapter_ids: list[uuid.UUID] | None = Field(default=None)


class CLOExtractRequest(BaseModel):
    document_id: uuid.UUID | None = Field(
        default=None,
        description="Optional syllabus document UUID; defaults to latest embedded syllabus in course",
    )


class ChapterCLOMappingRequest(BaseModel):
    clo_ids: list[uuid.UUID] = Field(
        default_factory=list,
        description="Complete list of CLO UUIDs mapped to this chapter",
    )


class CLOResponse(BaseModel):
    success: bool = True
    data: CourseCLODTO
    message: str = "CLO operation successful."


class CLOListResponse(BaseModel):
    success: bool = True
    data: CourseCLOListDTO
    message: str = "Course CLOs retrieved successfully."


class ChapterCLOListResponse(BaseModel):
    success: bool = True
    data: list[CourseCLODTO]
    message: str = "Chapter CLOs retrieved successfully."


class CLOActionResponse(BaseModel):
    success: bool = True
    message: str


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get(
    "/{course_id}/clos",
    response_model=CLOListResponse,
    status_code=status.HTTP_200_OK,
    summary="List all CLOs for a course",
)
async def list_course_clos(
    course_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    clo_service: Annotated[CLOService, Depends(get_clo_service)],
) -> CLOListResponse:
    try:
        data = await clo_service.list_course_clos(
            user_id=current_user.id,
            course_id=course_id,
        )
    except CLOCourseNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return CLOListResponse(success=True, data=data)


@router.post(
    "/{course_id}/clos",
    response_model=CLOResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a CLO manually for a course",
)
async def create_course_clo(
    course_id: uuid.UUID,
    payload: CLOCreateRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    clo_service: Annotated[CLOService, Depends(get_clo_service)],
) -> CLOResponse:
    try:
        dto = await clo_service.create_clo(
            user_id=current_user.id,
            course_id=course_id,
            code=payload.code,
            description=payload.description,
            chapter_ids=payload.chapter_ids,
            source="manual",
        )
    except (CLOCourseNotFoundError, CLOChapterNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except CLOConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except CLOValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return CLOResponse(success=True, data=dto, message="CLO created successfully.")


@router.patch(
    "/{course_id}/clos/{clo_id}",
    response_model=CLOResponse,
    status_code=status.HTTP_200_OK,
    summary="Update a CLO in a course",
)
async def update_course_clo(
    course_id: uuid.UUID,
    clo_id: uuid.UUID,
    payload: CLOUpdateRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    clo_service: Annotated[CLOService, Depends(get_clo_service)],
) -> CLOResponse:
    try:
        dto = await clo_service.update_clo(
            user_id=current_user.id,
            course_id=course_id,
            clo_id=clo_id,
            code=payload.code,
            description=payload.description,
            chapter_ids=payload.chapter_ids,
        )
    except (CLOCourseNotFoundError, CLOChapterNotFoundError, CLONotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except CLOConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except CLOValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return CLOResponse(success=True, data=dto, message="CLO updated successfully.")


@router.delete(
    "/{course_id}/clos/{clo_id}",
    response_model=CLOActionResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete a CLO from a course",
)
async def delete_course_clo(
    course_id: uuid.UUID,
    clo_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    clo_service: Annotated[CLOService, Depends(get_clo_service)],
) -> CLOActionResponse:
    try:
        await clo_service.delete_clo(
            user_id=current_user.id,
            course_id=course_id,
            clo_id=clo_id,
        )
    except (CLOCourseNotFoundError, CLONotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return CLOActionResponse(success=True, message="CLO deleted successfully.")


@router.post(
    "/{course_id}/clos/extract",
    response_model=CLOListResponse,
    status_code=status.HTTP_200_OK,
    summary="Extract CLOs automatically from uploaded Syllabus document via AI",
)
async def extract_course_clos_from_syllabus(
    course_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    clo_service: Annotated[CLOService, Depends(get_clo_service)],
    payload: CLOExtractRequest | None = None,
) -> CLOListResponse:
    try:
        data = await clo_service.extract_clos_from_syllabus(
            user_id=current_user.id,
            course_id=course_id,
            document_id=payload.document_id if payload else None,
            plan_code=current_user.current_plan_code or "free",
        )
    except CLOCourseNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except SyllabusDocumentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except QuotaExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Daily AI quota limit reached.",
        ) from exc
    except QuotaServiceUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Quota service temporarily unavailable (fail-closed).",
        ) from exc
    except GeminiRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="AI provider rate limit reached. Please try again shortly.",
        ) from exc
    except GeminiCircuitOpenError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI service circuit breaker open.",
        ) from exc
    except GeminiTimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="AI extraction timed out.",
        ) from exc

    return CLOListResponse(
        success=True,
        data=data,
        message="CLOs extracted from syllabus successfully.",
    )


@router.get(
    "/{course_id}/chapters/{chapter_id}/clos",
    response_model=ChapterCLOListResponse,
    status_code=status.HTTP_200_OK,
    summary="List CLOs mapped to a specific chapter",
)
async def list_chapter_clos(
    course_id: uuid.UUID,
    chapter_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    clo_service: Annotated[CLOService, Depends(get_clo_service)],
) -> ChapterCLOListResponse:
    try:
        items = await clo_service.list_chapter_clos(
            user_id=current_user.id,
            course_id=course_id,
            chapter_id=chapter_id,
        )
    except (CLOCourseNotFoundError, CLOChapterNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return ChapterCLOListResponse(success=True, data=items)


@router.put(
    "/{course_id}/chapters/{chapter_id}/clos",
    response_model=ChapterCLOListResponse,
    status_code=status.HTTP_200_OK,
    summary="Set CLO mappings for a specific chapter",
)
async def set_chapter_clos(
    course_id: uuid.UUID,
    chapter_id: uuid.UUID,
    payload: ChapterCLOMappingRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    clo_service: Annotated[CLOService, Depends(get_clo_service)],
) -> ChapterCLOListResponse:
    try:
        items = await clo_service.set_chapter_clos(
            user_id=current_user.id,
            course_id=course_id,
            chapter_id=chapter_id,
            clo_ids=payload.clo_ids,
        )
    except (CLOCourseNotFoundError, CLOChapterNotFoundError, CLONotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return ChapterCLOListResponse(
        success=True,
        data=items,
        message="Chapter CLO mappings updated successfully.",
    )

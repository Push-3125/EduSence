"""Course Learning Outcomes (CLO) API router (YC 5).

Strict layering: router delegates exclusively to CLOService (never imports repositories).
All endpoints enforce JWT auth + tenant ownership.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.security import get_current_active_user
from app.services.auth_service import UserDTO
from app.services.clo_service import (
    CLOChapterNotFoundError,
    CLOConflictError,
    CLOCourseNotFoundError,
    CLODTO,
    CLONotFoundError,
    CLOService,
    CLOValidationError,
    get_clo_service,
)
from app.services.quota_service import QuotaExceededError, QuotaServiceUnavailableError

router = APIRouter(prefix="/api/v1/courses", tags=["clos"])


class CLOData(BaseModel):
    id: uuid.UUID
    course_id: uuid.UUID
    code: str
    description: str
    source: str
    created_at: datetime
    updated_at: datetime


class CLOResponse(BaseModel):
    success: bool = True
    data: CLOData
    message: str = "CLO operation successful."


class CLOListResponse(BaseModel):
    success: bool = True
    data: list[CLOData]
    message: str = "CLOs retrieved successfully."


class CLOActionResponse(BaseModel):
    success: bool = True
    message: str


class CLOCreateRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=50, description="CLO code e.g. CLO1")
    description: str = Field(..., min_length=1, max_length=2000)


class CLOUpdateRequest(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=50)
    description: str | None = Field(default=None, min_length=1, max_length=2000)


class CLOExtractRequest(BaseModel):
    document_id: uuid.UUID | None = Field(
        default=None,
        description="Optional specific syllabus document ID to extract CLOs from.",
    )


class ChapterCLOMappingRequest(BaseModel):
    clo_ids: list[uuid.UUID] = Field(default_factory=list)


class CLOAutoMapResponse(BaseModel):
    success: bool = True
    data: dict[str, list[str]]
    message: str = "CLOs mapped to chapters successfully."


def _to_clo_data(dto: CLODTO) -> CLOData:
    return CLOData(
        id=dto.id,
        course_id=dto.course_id,
        code=dto.code,
        description=dto.description,
        source=dto.source,
        created_at=dto.created_at,
        updated_at=dto.updated_at,
    )


@router.get("/{course_id}/clos", response_model=CLOListResponse, status_code=status.HTTP_200_OK)
async def list_course_clos(
    course_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    clo_service: Annotated[CLOService, Depends(get_clo_service)],
) -> CLOListResponse:
    try:
        items = await clo_service.list_course_clos(course_id=course_id, user_id=current_user.id)
    except CLOCourseNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.") from exc
    return CLOListResponse(success=True, data=[_to_clo_data(i) for i in items])


@router.post("/{course_id}/clos", response_model=CLOResponse, status_code=status.HTTP_201_CREATED)
async def create_course_clo(
    course_id: uuid.UUID,
    payload: CLOCreateRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    clo_service: Annotated[CLOService, Depends(get_clo_service)],
) -> CLOResponse:
    try:
        item = await clo_service.create_clo(
            course_id=course_id,
            user_id=current_user.id,
            code=payload.code,
            description=payload.description,
        )
    except CLOCourseNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.") from exc
    except CLOConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except CLOValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return CLOResponse(success=True, data=_to_clo_data(item), message="CLO created successfully.")


@router.patch("/{course_id}/clos/{clo_id}", response_model=CLOResponse, status_code=status.HTTP_200_OK)
async def update_course_clo(
    course_id: uuid.UUID,
    clo_id: uuid.UUID,
    payload: CLOUpdateRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    clo_service: Annotated[CLOService, Depends(get_clo_service)],
) -> CLOResponse:
    try:
        item = await clo_service.update_clo(
            course_id=course_id,
            clo_id=clo_id,
            user_id=current_user.id,
            code=payload.code,
            description=payload.description,
        )
    except (CLOCourseNotFoundError, CLONotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except CLOConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except CLOValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return CLOResponse(success=True, data=_to_clo_data(item), message="CLO updated successfully.")


@router.delete("/{course_id}/clos/{clo_id}", response_model=CLOActionResponse, status_code=status.HTTP_200_OK)
async def delete_course_clo(
    course_id: uuid.UUID,
    clo_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    clo_service: Annotated[CLOService, Depends(get_clo_service)],
) -> CLOActionResponse:
    try:
        await clo_service.delete_clo(course_id=course_id, clo_id=clo_id, user_id=current_user.id)
    except (CLOCourseNotFoundError, CLONotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return CLOActionResponse(success=True, message="CLO deleted successfully.")


@router.post("/{course_id}/clos/extract", response_model=CLOListResponse, status_code=status.HTTP_200_OK)
async def extract_course_clos(
    course_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    clo_service: Annotated[CLOService, Depends(get_clo_service)],
    payload: CLOExtractRequest | None = None,
) -> CLOListResponse:
    try:
        items = await clo_service.extract_clos_from_syllabus(
            course_id=course_id,
            user_id=current_user.id,
            plan_code=getattr(current_user, "current_plan_code", None) or "free",
            document_id=payload.document_id if payload else None,
        )
    except CLOCourseNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.") from exc
    except CLOValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except QuotaExceededError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except QuotaServiceUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    return CLOListResponse(
        success=True,
        data=[_to_clo_data(i) for i in items],
        message="CLOs extracted from syllabus successfully.",
    )


@router.post("/{course_id}/clos/auto-map", response_model=CLOAutoMapResponse, status_code=status.HTTP_200_OK)
async def auto_map_course_clos(
    course_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    clo_service: Annotated[CLOService, Depends(get_clo_service)],
) -> CLOAutoMapResponse:
    try:
        mapping = await clo_service.auto_map_clos_to_chapters(
            course_id=course_id,
            user_id=current_user.id,
            plan_code=getattr(current_user, "current_plan_code", None) or "free",
        )
    except CLOCourseNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.") from exc
    except QuotaExceededError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except QuotaServiceUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    return CLOAutoMapResponse(success=True, data=mapping)


@router.get(
    "/{course_id}/chapters/{chapter_id}/clos",
    response_model=CLOListResponse,
    status_code=status.HTTP_200_OK,
)
async def get_chapter_clos(
    course_id: uuid.UUID,
    chapter_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    clo_service: Annotated[CLOService, Depends(get_clo_service)],
) -> CLOListResponse:
    try:
        items = await clo_service.get_chapter_clos(
            course_id=course_id, chapter_id=chapter_id, user_id=current_user.id
        )
    except (CLOCourseNotFoundError, CLOChapterNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return CLOListResponse(success=True, data=[_to_clo_data(i) for i in items])


@router.put(
    "/{course_id}/chapters/{chapter_id}/clos",
    response_model=CLOListResponse,
    status_code=status.HTTP_200_OK,
)
async def set_chapter_clos(
    course_id: uuid.UUID,
    chapter_id: uuid.UUID,
    payload: ChapterCLOMappingRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    clo_service: Annotated[CLOService, Depends(get_clo_service)],
) -> CLOListResponse:
    try:
        items = await clo_service.set_chapter_clos(
            course_id=course_id,
            chapter_id=chapter_id,
            user_id=current_user.id,
            clo_ids=payload.clo_ids,
        )
    except (CLOCourseNotFoundError, CLOChapterNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return CLOListResponse(
        success=True,
        data=[_to_clo_data(i) for i in items],
        message="Chapter CLO mappings updated successfully.",
    )

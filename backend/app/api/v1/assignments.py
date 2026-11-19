"""Assignments CRUD API router for academic study management (US 2.6)."""

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel, Field, field_validator
from pydantic_core import PydanticCustomError

from app.core.security import get_current_active_user
from app.services.assignment_service import (
    _UNSET,
    AssignmentAlreadyGradingError,
    AssignmentDTO,
    AssignmentFileDTO,
    AssignmentFileLimitError,
    AssignmentFileNotFoundError,
    AssignmentNotFoundError,
    AssignmentService,
    AssignmentValidationError,
    CourseNotFoundError,
    FileTooLargeError,
    NoAssignmentFilesError,
    UnsupportedFileTypeError,
    get_assignment_service,
)
from app.services.quota_service import QuotaExceededError, QuotaServiceUnavailableError
from app.services.auth_service import UserDTO

router = APIRouter(prefix="/api/v1/assignments", tags=["assignments"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class AssignmentCreateRequest(BaseModel):
    """Payload schema for creating a new assignment."""

    course_id: uuid.UUID = Field(..., description="Target course UUID")
    title: str = Field(
        ..., min_length=1, max_length=255, description="Assignment title or task name"
    )
    description: str | None = Field(
        default=None, description="Detailed instructions, syllabus, or notes"
    )
    due_at: datetime | None = Field(
        default=None, description="Due date and time with timezone"
    )
    priority: str = Field(
        default="medium",
        pattern="^(low|medium|high)$",
        description="Assignment priority ('low', 'medium', 'high')",
    )
    status: str = Field(
        default="pending",
        pattern="^(pending|in_progress|completed)$",
        description="Assignment status ('pending', 'in_progress', 'completed')",
    )

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        """Ensure title is not empty or composed solely of whitespace."""
        stripped = value.strip()
        if not stripped:
            raise PydanticCustomError(
                "value_error", "Assignment title cannot be empty or whitespace."
            )
        return stripped

    @field_validator("description")
    @classmethod
    def strip_description(cls, value: str | None) -> str | None:
        """Strip whitespace from optional description."""
        if value is not None:
            stripped = value.strip()
            return stripped or None
        return None


class AssignmentUpdateRequest(BaseModel):
    """Payload schema for updating existing assignment attributes."""

    course_id: uuid.UUID | None = Field(
        default=None, description="Reassigned course UUID"
    )
    title: str | None = Field(
        default=None, min_length=1, max_length=255, description="Assignment title"
    )
    description: str | None = Field(
        default=None, description="Detailed instructions, syllabus, or notes"
    )
    due_at: datetime | None = Field(
        default=None, description="Due date and time with timezone"
    )
    priority: str | None = Field(
        default=None,
        pattern="^(low|medium|high)$",
        description="Assignment priority ('low', 'medium', 'high')",
    )
    status: str | None = Field(
        default=None,
        pattern="^(pending|in_progress|completed)$",
        description="Assignment status ('pending', 'in_progress', 'completed')",
    )

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        """Ensure title is not empty or whitespace if provided."""
        if value is not None:
            stripped = value.strip()
            if not stripped:
                raise PydanticCustomError(
                    "value_error", "Assignment title cannot be empty or whitespace."
                )
            return stripped
        return None

    @field_validator("description")
    @classmethod
    def strip_description(cls, value: str | None) -> str | None:
        """Strip whitespace from optional description."""
        if value is not None:
            stripped = value.strip()
            return stripped or None
        return None


class AssignmentFileData(BaseModel):
    """Data payload representing an uploaded file attached to an assignment."""

    id: uuid.UUID
    assignment_id: uuid.UUID
    file_name: str
    file_type: str
    file_size_bytes: int
    created_at: datetime
    download_url: str


class AssignmentFileUploadResponse(BaseModel):
    """Standardized response envelope for uploading an assignment submission file."""

    success: bool = True
    data: AssignmentFileData
    message: str = "Tệp bài làm đã được tải lên thành công."


class AssignmentData(BaseModel):
    """Data payload representing assignment attributes."""

    id: uuid.UUID
    course_id: uuid.UUID
    title: str
    description: str | None = None
    due_at: datetime | None = None
    priority: str
    status: str
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    ai_review_status: str = "none"
    ai_score: float | None = None
    ai_max_score: float = 10.0
    ai_feedback: str | None = None
    ai_rubric_breakdown: list[dict[str, Any]] | None = None
    ai_reviewed_at: datetime | None = None
    is_system_generated: bool = False
    files: list[AssignmentFileData] = Field(default_factory=list)


class AssignmentResponse(BaseModel):
    """Standardized API single assignment response envelope."""

    success: bool = True
    data: AssignmentData
    message: str = "Assignment operation successful."


class AssignmentListData(BaseModel):
    """Data payload for paginated assignment listing."""

    items: list[AssignmentData]
    total: int
    skip: int
    limit: int


class AssignmentListResponse(BaseModel):
    """Standardized API list response envelope for assignments."""

    success: bool = True
    data: AssignmentListData
    message: str = "Assignments retrieved successfully."


class AssignmentActionResponse(BaseModel):
    """Standardized API response envelope for mutation actions without data payload."""

    success: bool = True
    message: str


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------


def _to_file_data(dto: AssignmentFileDTO) -> AssignmentFileData:
    """Map AssignmentFileDTO to presentation AssignmentFileData schema."""
    return AssignmentFileData(
        id=dto.id,
        assignment_id=dto.assignment_id,
        file_name=dto.file_name,
        file_type=dto.file_type,
        file_size_bytes=dto.file_size_bytes,
        created_at=dto.created_at,
        download_url=dto.download_url,
    )


def _to_assignment_data(dto: AssignmentDTO) -> AssignmentData:
    """Map domain AssignmentDTO to presentation AssignmentData schema."""
    return AssignmentData(
        id=dto.id,
        course_id=dto.course_id,
        title=dto.title,
        description=dto.description,
        due_at=dto.due_at,
        priority=dto.priority,
        status=dto.status,
        completed_at=dto.completed_at,
        created_at=dto.created_at,
        updated_at=dto.updated_at,
        ai_review_status=dto.ai_review_status,
        ai_score=dto.ai_score,
        ai_max_score=dto.ai_max_score,
        ai_feedback=dto.ai_feedback,
        ai_rubric_breakdown=dto.ai_rubric_breakdown,
        ai_reviewed_at=dto.ai_reviewed_at,
        is_system_generated=dto.is_system_generated,
        files=[_to_file_data(f) for f in dto.files],
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post("", response_model=AssignmentResponse, status_code=status.HTTP_201_CREATED)
async def create_assignment(
    payload: AssignmentCreateRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    assignment_service: Annotated[AssignmentService, Depends(get_assignment_service)],
) -> AssignmentResponse:
    """Create a new assignment under a course owned by the authenticated student."""
    try:
        dto = await assignment_service.create_assignment(
            user_id=current_user.id,
            course_id=payload.course_id,
            title=payload.title,
            description=payload.description,
            due_at=payload.due_at,
            priority=payload.priority,
            status=payload.status,
        )
    except CourseNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        ) from exc
    except AssignmentValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    return AssignmentResponse(
        success=True,
        data=_to_assignment_data(dto),
        message="Assignment created successfully.",
    )


@router.get("", response_model=AssignmentListResponse, status_code=status.HTTP_200_OK)
async def list_assignments(
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    assignment_service: Annotated[AssignmentService, Depends(get_assignment_service)],
    course_id: Annotated[
        uuid.UUID | None,
        Query(description="Filter assignments by course UUID"),
    ] = None,
    status_filter: Annotated[
        str | None,
        Query(
            alias="status",
            pattern="^(pending|in_progress|completed)$",
            description="Filter by assignment status",
        ),
    ] = None,
    priority: Annotated[
        str | None,
        Query(
            pattern="^(low|medium|high)$",
            description="Filter by priority level",
        ),
    ] = None,
    skip: Annotated[
        int,
        Query(ge=0, description="Offset count for pagination"),
    ] = 0,
    limit: Annotated[
        int,
        Query(ge=1, le=100, description="Maximum items per page"),
    ] = 50,
) -> AssignmentListResponse:
    """List paginated assignments for the authenticated student with optional filters."""
    try:
        dtos, total = await assignment_service.list_assignments(
            user_id=current_user.id,
            course_id=course_id,
            status=status_filter,
            priority=priority,
            skip=skip,
            limit=limit,
        )
    except AssignmentValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    return AssignmentListResponse(
        success=True,
        data=AssignmentListData(
            items=[_to_assignment_data(dto) for dto in dtos],
            total=total,
            skip=skip,
            limit=limit,
        ),
        message="Assignments retrieved successfully.",
    )


@router.get("/{assignment_id}", response_model=AssignmentResponse, status_code=status.HTTP_200_OK)
async def get_assignment(
    assignment_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    assignment_service: Annotated[AssignmentService, Depends(get_assignment_service)],
) -> AssignmentResponse:
    """Retrieve details of a single assignment owned by the student."""
    try:
        dto = await assignment_service.get_assignment(
            assignment_id=assignment_id,
            user_id=current_user.id,
        )
    except AssignmentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assignment not found.",
        ) from exc

    return AssignmentResponse(
        success=True,
        data=_to_assignment_data(dto),
        message="Assignment retrieved successfully.",
    )


@router.put("/{assignment_id}", response_model=AssignmentResponse, status_code=status.HTTP_200_OK)
async def update_assignment(
    assignment_id: uuid.UUID,
    payload: AssignmentUpdateRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    assignment_service: Annotated[AssignmentService, Depends(get_assignment_service)],
) -> AssignmentResponse:
    """Update an assignment owned by the authenticated student."""
    try:
        dto = await assignment_service.update_assignment(
            assignment_id=assignment_id,
            user_id=current_user.id,
            course_id=payload.course_id if "course_id" in payload.model_fields_set else _UNSET,
            title=payload.title if "title" in payload.model_fields_set else _UNSET,
            description=payload.description if "description" in payload.model_fields_set else _UNSET,
            due_at=payload.due_at if "due_at" in payload.model_fields_set else _UNSET,
            priority=payload.priority if "priority" in payload.model_fields_set else _UNSET,
            status=payload.status if "status" in payload.model_fields_set else _UNSET,
        )
    except AssignmentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assignment not found.",
        ) from exc
    except CourseNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        ) from exc
    except AssignmentValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    return AssignmentResponse(
        success=True,
        data=_to_assignment_data(dto),
        message="Assignment updated successfully.",
    )


@router.patch("/{assignment_id}", response_model=AssignmentResponse, status_code=status.HTTP_200_OK)
async def patch_assignment(
    assignment_id: uuid.UUID,
    payload: AssignmentUpdateRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    assignment_service: Annotated[AssignmentService, Depends(get_assignment_service)],
) -> AssignmentResponse:
    """Partially update an assignment owned by the authenticated student."""
    return await update_assignment(
        assignment_id=assignment_id,
        payload=payload,
        current_user=current_user,
        assignment_service=assignment_service,
    )


@router.delete("/{assignment_id}", response_model=AssignmentActionResponse, status_code=status.HTTP_200_OK)
async def delete_assignment(
    assignment_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    assignment_service: Annotated[AssignmentService, Depends(get_assignment_service)],
) -> AssignmentActionResponse:
    """Permanently delete an assignment owned by the authenticated student."""
    try:
        await assignment_service.delete_assignment(
            assignment_id=assignment_id,
            user_id=current_user.id,
        )
    except AssignmentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assignment not found.",
        ) from exc

    return AssignmentActionResponse(
        success=True,
        message="Assignment deleted successfully.",
    )


@router.post(
    "/{assignment_id}/files",
    response_model=AssignmentFileUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a submission file for a project / assignment",
)
async def upload_assignment_file(
    assignment_id: uuid.UUID,
    file: Annotated[UploadFile, File(...)],
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    assignment_service: Annotated[AssignmentService, Depends(get_assignment_service)],
) -> AssignmentFileUploadResponse:
    """Upload and attach a project/assignment file (PDF, DOCX, PPTX, image, or source code)."""
    file_bytes = await file.read()
    try:
        dto = await assignment_service.upload_assignment_file(
            user_id=current_user.id,
            assignment_id=assignment_id,
            file_name=file.filename or "submission.txt",
            file_bytes=file_bytes,
            raw_content_type=file.content_type,
        )
    except AssignmentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignment not found.") from exc
    except FileTooLargeError as exc:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=str(exc)) from exc
    except (UnsupportedFileTypeError, AssignmentFileLimitError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return AssignmentFileUploadResponse(
        success=True,
        data=_to_file_data(dto),
        message="Tệp bài làm đã được tải lên thành công.",
    )


@router.delete(
    "/{assignment_id}/files/{file_id}",
    response_model=AssignmentActionResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete an uploaded assignment submission file",
)
async def delete_assignment_file(
    assignment_id: uuid.UUID,
    file_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    assignment_service: Annotated[AssignmentService, Depends(get_assignment_service)],
) -> AssignmentActionResponse:
    """Remove an attached file from both MinIO and PostgreSQL."""
    try:
        await assignment_service.delete_assignment_file(
            user_id=current_user.id,
            assignment_id=assignment_id,
            file_id=file_id,
        )
    except AssignmentFileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignment file not found.") from exc

    return AssignmentActionResponse(
        success=True,
        message="Tệp bài làm đã được xóa thành công.",
    )


@router.get(
    "/{assignment_id}/files/{file_id}/download",
    summary="Download an uploaded assignment submission file",
)
async def download_assignment_file(
    assignment_id: uuid.UUID,
    file_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    assignment_service: Annotated[AssignmentService, Depends(get_assignment_service)],
) -> Response:
    """Download file bytes enforcing strict tenant ownership."""
    try:
        content, file_name, mime_type = await assignment_service.download_assignment_file(
            user_id=current_user.id,
            assignment_id=assignment_id,
            file_id=file_id,
        )
    except AssignmentFileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignment file not found.") from exc

    return Response(
        content=content,
        media_type=mime_type,
        headers={"Content-Disposition": f'attachment; filename="{file_name}"'},
    )


@router.post(
    "/{assignment_id}/ai-review",
    response_model=AssignmentResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Trigger asynchronous AI grading & review for uploaded assignment files",
)
async def trigger_assignment_ai_review(
    assignment_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    assignment_service: Annotated[AssignmentService, Depends(get_assignment_service)],
) -> AssignmentResponse:
    """Enqueue Celery task to extract and evaluate uploaded project/assignment files."""
    try:
        dto = await assignment_service.enqueue_ai_review(
            user_id=current_user.id,
            assignment_id=assignment_id,
            plan_code=current_user.current_plan_code or "free",
        )
    except AssignmentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignment not found.") from exc
    except NoAssignmentFilesError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except AssignmentAlreadyGradingError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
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

    return AssignmentResponse(
        success=True,
        data=_to_assignment_data(dto),
        message="Đã đưa bài tập vào hàng đợi chấm và nhận xét AI.",
    )

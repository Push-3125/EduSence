"""Courses CRUD API router for academic study management (US 2.5)."""

import logging
import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator
from pydantic_core import PydanticCustomError

from app.clients.redis_client import get_redis_client
from app.core.security import get_current_active_user
from app.providers.gemini_adapter import (
    GeminiCircuitOpenError,
    GeminiRateLimitError,
    GeminiTimeoutError,
)
from app.services.auth_service import UserDTO
from app.services.chapter_service import (
    ChapterCourseNotFoundError,
    ChapterNotFoundError,
    ChapterService,
    ChapterServiceError,
    ChapterValidationError,
    CourseSyllabusMetadataDTO,
    get_chapter_edit_service,
    get_chapter_read_service,
    get_chapter_service,
)
from app.services.course_service import (
    CourseConflictError,
    CourseDTO,
    CourseNotFoundError,
    CourseService,
    CourseServiceError,
    CourseValidationError,
    get_course_service,
)
from app.services.course_summary_service import (
    CourseNotFoundError as SummaryCourseNotFoundError,
    CourseSummaryDTO,
    CourseSummaryError,
    CourseSummaryNotFoundError,
    CourseSummaryService,
    CourseSummaryValidationError,
    NoEmbeddedDocumentsError,
    get_course_summary_service,
)
from app.services.quota_service import (
    QuotaExceededError,
    QuotaServiceUnavailableError,
)
from app.services.summary_service import (
    DEFAULT_SCOPE_MODE,
    MAX_SUMMARY_CONTENT_CHARS,
    EditedSummaryOverwriteConfirmationError,
    EmptyDocumentError,
    InvalidSummaryScopeError,
    SummaryDTO,
    SummaryNotFoundError,
    SummaryService,
    get_summary_service,
)

router = APIRouter(prefix="/api/v1/courses", tags=["courses"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class CourseCreateRequest(BaseModel):
    """Payload schema for creating a new university course."""

    name: str = Field(
        ..., min_length=1, max_length=255, description="Course title or subject name"
    )
    course_code: str | None = Field(
        default=None, max_length=50, description="Course code (e.g. CS101, MATH201)"
    )
    description: str | None = Field(
        default=None, description="Course syllabus, description, or notes"
    )
    instructor: str | None = Field(
        default=None, max_length=255, description="Instructor or professor name"
    )
    semester: str | None = Field(
        default=None, max_length=50, description="Semester or term (e.g. Fall 2026, Semester 1)"
    )
    academic_year: str | None = Field(
        default=None, max_length=20, description="Academic year (e.g. 2026-2027)"
    )
    status: str = Field(
        default="active",
        pattern="^(active|archived)$",
        description="Course status ('active' or 'archived')",
    )

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        """Ensure course name is not empty or composed solely of whitespace."""
        stripped = value.strip()
        if not stripped:
            raise PydanticCustomError("value_error", "Course name cannot be empty or whitespace.")
        return stripped

    @field_validator("course_code", "instructor", "semester", "academic_year", "description")
    @classmethod
    def strip_optional_strings(cls, value: str | None) -> str | None:
        """Strip surrounding whitespace from optional text attributes."""
        if value is not None:
            stripped = value.strip()
            return stripped or None
        return None


class CourseUpdateRequest(BaseModel):
    """Payload schema for updating existing course attributes."""

    name: str | None = Field(
        default=None, min_length=1, max_length=255, description="Course title or subject name"
    )
    course_code: str | None = Field(
        default=None, max_length=50, description="Course code (e.g. CS101)"
    )
    description: str | None = Field(
        default=None, description="Course syllabus, description, or notes"
    )
    instructor: str | None = Field(
        default=None, max_length=255, description="Instructor or professor name"
    )
    semester: str | None = Field(
        default=None, max_length=50, description="Semester or term"
    )
    academic_year: str | None = Field(
        default=None, max_length=20, description="Academic year"
    )
    status: str | None = Field(
        default=None,
        pattern="^(active|archived)$",
        description="Course status ('active' or 'archived')",
    )

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        """Ensure course name is not empty or whitespace if provided."""
        if value is not None:
            stripped = value.strip()
            if not stripped:
                raise PydanticCustomError("value_error", "Course name cannot be empty or whitespace.")
            return stripped
        return None

    @field_validator("course_code", "instructor", "semester", "academic_year", "description")
    @classmethod
    def strip_optional_strings(cls, value: str | None) -> str | None:
        """Strip surrounding whitespace from optional text attributes."""
        if value is not None:
            stripped = value.strip()
            return stripped or None
        return None


class CourseData(BaseModel):
    """Data payload representing course attributes."""

    id: uuid.UUID
    user_id: uuid.UUID
    course_code: str | None = None
    name: str
    description: str | None = None
    instructor: str | None = None
    semester: str | None = None
    academic_year: str | None = None
    status: str
    has_syllabus: bool = False
    syllabus_clos: list[Any] = Field(default_factory=list)
    reference_mode: str = "content_driven"
    syllabus_status_message: str | None = None
    created_at: datetime
    updated_at: datetime


class CourseResponse(BaseModel):
    """Standardized API single course success response envelope."""

    success: bool = True
    data: CourseData
    message: str = "Course operation successful."


class CourseListData(BaseModel):
    """Data payload for paginated course listing."""

    items: list[CourseData]
    total: int
    skip: int
    limit: int


class CourseListResponse(BaseModel):
    """Standardized API list response envelope for courses."""

    success: bool = True
    data: CourseListData
    message: str = "Courses retrieved successfully."


class CourseActionResponse(BaseModel):
    """Standardized API response envelope for mutation actions without data payload."""

    success: bool = True
    message: str


class CourseSummaryRequest(BaseModel):
    """Payload schema for progress-based course summarization."""

    scope_mode: str = Field(
        default=DEFAULT_SCOPE_MODE,
        description=(
            "Progress scope mode: 'chapter_current' (default), 'chapter_cluster', or 'document_outline'"
        ),
    )
    chapter_id: uuid.UUID | None = Field(
        default=None,
        description="Target chapter UUID when scope_mode='chapter_current'",
    )
    chapter_ids: list[uuid.UUID] | None = Field(
        default=None,
        description="Selected ready chapter UUIDs (>= 2) when scope_mode='chapter_cluster'",
    )
    document_id: uuid.UUID | None = Field(
        default=None,
        description="Optional target document UUID for 'document_outline' or 'chapter_current'",
    )
    force_refresh: bool = Field(
        default=True,
        description="Whether to force regeneration of summary even if one already exists",
    )
    overwrite_edited: bool = Field(
        default=False,
        description="Whether to overwrite user-edited chapter/cluster/outline summaries when regenerating",
    )


class ChapterSummarizeRequest(BaseModel):
    """Payload schema for summarizing or regenerating a single chapter ('chapter_current')."""

    overwrite_edited: bool = Field(
        default=False,
        description="Explicit confirmation to overwrite a manually edited chapter summary (is_edited=true)",
    )


class CourseScopedSummaryListResponse(BaseModel):
    """Standardized API list response envelope for course-scoped cluster and outline summaries."""

    success: bool = True
    data: list[SummaryDTO]
    message: str = "Course scoped summaries retrieved successfully."


class SummaryContentUpdateRequest(BaseModel):
    """Payload schema for inline Markdown editing of chapter or course summaries."""

    content: str = Field(
        ...,
        min_length=1,
        max_length=MAX_SUMMARY_CONTENT_CHARS,
        description="Updated Markdown or plain-text summary content",
    )

    @field_validator("content")
    @classmethod
    def validate_non_empty_content(cls, value: str) -> str:
        """Reject whitespace-only summary content while preserving Markdown formatting."""
        cleaned = value.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n").strip()
        if not cleaned:
            raise PydanticCustomError(
                "value_error",
                "Summary content cannot be empty or whitespace.",
            )
        return cleaned


class CourseSummaryData(BaseModel):
    """Data payload representing a course summary and extracted chapters."""

    id: uuid.UUID
    course_id: uuid.UUID
    overview: str
    is_edited: bool = False
    chapters: list[dict[str, Any]]
    key_concepts: list[dict[str, Any]]
    status: str
    source_document_ids: list[str]
    has_syllabus: bool = False
    reference_mode: str = "content_driven"
    syllabus_status_message: str | None = None
    created_at: datetime
    updated_at: datetime


class CourseSummaryResponse(BaseModel):
    """Standardized API response envelope for course summary."""

    success: bool = True
    data: CourseSummaryData | None = None
    scoped_summary: SummaryDTO | None = None
    has_syllabus: bool = False
    reference_mode: str = "content_driven"
    syllabus_status_message: str | None = None
    message: str = "Course summary operation successful."


class ChapterListItemData(BaseModel):
    """Lightweight chapter item for course chapter list view (0-token read)."""

    id: uuid.UUID
    chapter_index: int
    title: str
    short_description: str
    source_document_id: uuid.UUID | None = None
    start_page: int | None = None
    end_page: int | None = None
    source_mode: str = "lecture_1to1"
    status: str = "ready"
    is_edited: bool = False
    confidence_score: float | None = None
    confidence_level: str | None = None
    confidence_breakdown: dict[str, Any] | None = None
    updated_at: datetime


class CourseChapterListData(BaseModel):
    """Data payload for course chapters listing and syllabus mode metadata."""

    items: list[ChapterListItemData]
    total: int
    has_syllabus: bool = False
    reference_mode: str = "content_driven"
    syllabus_status_message: str | None = None


class CourseChapterListResponse(BaseModel):
    """Standardized API response envelope for course chapters list."""

    success: bool = True
    data: CourseChapterListData
    message: str = "Course chapters retrieved successfully."


class ChapterDetailData(BaseModel):
    """Full cached chapter detail payload (0-token read)."""

    id: uuid.UUID
    course_id: uuid.UUID
    course_title: str
    chapter_index: int
    title: str
    short_description: str
    detailed_summary: str
    content: str = ""
    is_edited: bool = False
    key_topics: list[str]
    key_concepts: list[dict[str, Any]]
    source_document_id: uuid.UUID | None = None
    start_page: int | None = None
    end_page: int | None = None
    start_chunk_index: int | None = None
    end_chunk_index: int | None = None
    source_mode: str = "lecture_1to1"
    status: str = "ready"
    confidence_score: float | None = None
    confidence_level: str | None = None
    confidence_breakdown: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime


class CourseChapterDetailResponse(BaseModel):
    """Standardized API response envelope for a single chapter detail view."""

    success: bool = True
    data: ChapterDetailData
    message: str = "Chapter detail retrieved successfully."


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------


def _to_course_data(
    dto: CourseDTO,
    syllabus_meta: CourseSyllabusMetadataDTO | None = None,
) -> CourseData:
    """Map domain CourseDTO to presentation CourseData schema."""
    return CourseData(
        id=dto.id,
        user_id=dto.user_id,
        course_code=dto.course_code,
        name=dto.name,
        description=dto.description,
        instructor=dto.instructor,
        semester=dto.semester,
        academic_year=dto.academic_year,
        status=dto.status,
        has_syllabus=syllabus_meta.has_syllabus if syllabus_meta else False,
        syllabus_clos=syllabus_meta.syllabus_clos if syllabus_meta else [],
        reference_mode=syllabus_meta.reference_mode if syllabus_meta else "content_driven",
        syllabus_status_message=syllabus_meta.syllabus_status_message if syllabus_meta else None,
        created_at=dto.created_at,
        updated_at=dto.updated_at,
    )


def _to_summary_data(
    dto: CourseSummaryDTO,
    has_syllabus: bool = False,
    reference_mode: str = "content_driven",
    syllabus_status_message: str | None = None,
) -> CourseSummaryData:
    """Map domain CourseSummaryDTO to presentation CourseSummaryData schema."""
    return CourseSummaryData(
        id=dto.id,
        course_id=dto.course_id,
        overview=dto.overview,
        is_edited=bool(getattr(dto, "is_edited", False)),
        chapters=dto.chapters,
        key_concepts=dto.key_concepts,
        status=dto.status,
        source_document_ids=dto.source_document_ids,
        has_syllabus=has_syllabus,
        reference_mode=reference_mode,
        syllabus_status_message=syllabus_status_message,
        created_at=dto.created_at,
        updated_at=dto.updated_at,
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post("", response_model=CourseResponse, status_code=status.HTTP_201_CREATED)
async def create_course(
    payload: CourseCreateRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    course_service: Annotated[CourseService, Depends(get_course_service)],
) -> CourseResponse:
    """Create a new academic course belonging strictly to the authenticated student."""
    try:
        dto = await course_service.create_course(
            user_id=current_user.id,
            name=payload.name,
            course_code=payload.course_code,
            description=payload.description,
            instructor=payload.instructor,
            semester=payload.semester,
            academic_year=payload.academic_year,
            status=payload.status,
        )
    except CourseConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except CourseValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except CourseServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    return CourseResponse(
        success=True,
        data=_to_course_data(dto),
        message="Course created successfully.",
    )


@router.get("", response_model=CourseListResponse, status_code=status.HTTP_200_OK)
async def list_courses(
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    course_service: Annotated[CourseService, Depends(get_course_service)],
    course_status: str | None = Query(
        default=None,
        alias="status",
        description="Filter by course status: 'active' or 'archived'",
    ),
    semester: str | None = Query(
        default=None,
        description="Filter by semester",
    ),
    academic_year: str | None = Query(
        default=None,
        description="Filter by academic year",
    ),
    skip: int = Query(
        default=0,
        ge=0,
        description="Number of records to skip for pagination",
    ),
    limit: int = Query(
        default=50,
        ge=1,
        le=100,
        description="Maximum number of records to return",
    ),
) -> CourseListResponse:
    """Retrieve paginated list of courses belonging exclusively to the authenticated student."""
    try:
        items, total = await course_service.list_courses(
            user_id=current_user.id,
            status=course_status,
            semester=semester,
            academic_year=academic_year,
            skip=skip,
            limit=limit,
        )
    except CourseValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    return CourseListResponse(
        success=True,
        data=CourseListData(
            items=[_to_course_data(c) for c in items],
            total=total,
            skip=skip,
            limit=limit,
        ),
        message="Courses retrieved successfully.",
    )


@router.get("/{course_id}", response_model=CourseResponse, status_code=status.HTTP_200_OK)
async def get_course(
    course_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    course_service: Annotated[CourseService, Depends(get_course_service)],
    chapter_read_service: Annotated[ChapterService, Depends(get_chapter_read_service)],
) -> CourseResponse:
    """Retrieve a single course by ID. Returns 404 if not found or belongs to another user."""
    try:
        dto = await course_service.get_course(
            course_id=course_id,
            user_id=current_user.id,
        )
        syllabus_meta = await chapter_read_service.get_course_syllabus_metadata(
            user_id=current_user.id,
            course_id=course_id,
        )
    except (CourseNotFoundError, ChapterCourseNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        ) from exc

    return CourseResponse(
        success=True,
        data=_to_course_data(dto, syllabus_meta=syllabus_meta),
        message="Course retrieved successfully.",
    )


@router.put("/{course_id}", response_model=CourseResponse, status_code=status.HTTP_200_OK)
async def update_course_put(
    course_id: uuid.UUID,
    payload: CourseUpdateRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    course_service: Annotated[CourseService, Depends(get_course_service)],
) -> CourseResponse:
    """Update course attributes via PUT."""
    update_data = payload.model_dump(exclude_unset=True)
    try:
        dto = await course_service.update_course(
            course_id=course_id,
            user_id=current_user.id,
            **update_data,
        )
    except (CourseNotFoundError, SummaryCourseNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        ) from exc
    except CourseConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except CourseValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except CourseServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    return CourseResponse(
        success=True,
        data=_to_course_data(dto),
        message="Course updated successfully.",
    )


@router.patch("/{course_id}", response_model=CourseResponse, status_code=status.HTTP_200_OK)
async def update_course_patch(
    course_id: uuid.UUID,
    payload: CourseUpdateRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    course_service: Annotated[CourseService, Depends(get_course_service)],
) -> CourseResponse:
    """Partially update course attributes via PATCH."""
    update_data = payload.model_dump(exclude_unset=True)
    try:
        dto = await course_service.update_course(
            course_id=course_id,
            user_id=current_user.id,
            **update_data,
        )
    except (CourseNotFoundError, SummaryCourseNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        ) from exc
    except CourseConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except CourseValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except CourseServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    return CourseResponse(
        success=True,
        data=_to_course_data(dto),
        message="Course updated successfully.",
    )


@router.post("/{course_id}/archive", response_model=CourseResponse, status_code=status.HTTP_200_OK)
async def archive_course(
    course_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    course_service: Annotated[CourseService, Depends(get_course_service)],
) -> CourseResponse:
    """Archive an academic course."""
    try:
        dto = await course_service.archive_course(
            course_id=course_id,
            user_id=current_user.id,
        )
    except (CourseNotFoundError, SummaryCourseNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        ) from exc

    return CourseResponse(
        success=True,
        data=_to_course_data(dto),
        message="Course archived successfully.",
    )


@router.delete("/{course_id}", response_model=CourseActionResponse, status_code=status.HTTP_200_OK)
async def delete_course(
    course_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    course_service: Annotated[CourseService, Depends(get_course_service)],
) -> CourseActionResponse:
    """Permanently delete a course owned by the authenticated student."""
    try:
        await course_service.delete_course(
            course_id=course_id,
            user_id=current_user.id,
        )
    except (CourseNotFoundError, SummaryCourseNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        ) from exc

    return CourseActionResponse(
        success=True,
        message="Course deleted successfully.",
    )


@router.get(
    "/{course_id}/summary",
    response_model=CourseSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Get course-level summary and chapters",
)
async def get_course_summary(
    course_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    summary_service: Annotated[CourseSummaryService, Depends(get_course_summary_service)],
) -> CourseSummaryResponse:
    """Retrieve existing course-level summary and extracted chapters."""
    try:
        dto, syllabus_meta = await summary_service.get_summary_with_syllabus_status(
            user_id=current_user.id,
            course_id=course_id,
        )
    except (CourseNotFoundError, SummaryCourseNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        ) from exc

    has_syllabus = bool(syllabus_meta.get("has_syllabus", False))
    reference_mode = str(syllabus_meta.get("reference_mode", "content_driven"))
    status_msg = syllabus_meta.get("syllabus_status_message")
    if not dto:
        return CourseSummaryResponse(
            success=True,
            data=None,
            has_syllabus=has_syllabus,
            reference_mode=reference_mode,
            syllabus_status_message=status_msg,
            message="No summary exists for this course yet.",
        )
    return CourseSummaryResponse(
        success=True,
        data=_to_summary_data(
            dto,
            has_syllabus=has_syllabus,
            reference_mode=reference_mode,
            syllabus_status_message=status_msg,
        ),
        has_syllabus=has_syllabus,
        reference_mode=reference_mode,
        syllabus_status_message=status_msg,
        message="Course summary retrieved successfully.",
    )


@router.post(
    "/{course_id}/summary",
    response_model=CourseSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate or update course-level summary",
)
async def generate_course_summary(
    course_id: uuid.UUID,
    payload: CourseSummaryRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    summary_service: Annotated[CourseSummaryService, Depends(get_course_summary_service)],
) -> CourseSummaryResponse:
    """Generate course summary, extracting chapters and key concepts."""
    lock_key = f"summary_lock:{course_id}"
    redis_client = None
    lock_acquired = False
    try:
        redis_client = get_redis_client()
        acquired = await redis_client.set(lock_key, str(current_user.id), nx=True, ex=180)
        lock_acquired = bool(acquired)
        if not lock_acquired:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Đang tóm tắt môn học này, vui lòng đợi quá trình hiện tại hoàn tất.",
            )
    except HTTPException:
        raise
    except Exception as redis_exc:
        logging.getLogger("edusense.api.courses").warning(
            "Summary lock unavailable for course=%s: %s", course_id, redis_exc
        )
        redis_client = None

    try:
        gen_kwargs: dict[str, Any] = {
            "user_id": current_user.id,
            "course_id": course_id,
            "plan_code": current_user.current_plan_code or "free",
            "force_refresh": payload.force_refresh,
        }
        import inspect

        sig = inspect.signature(summary_service.generate_or_update_summary)
        if "overwrite_edited" in sig.parameters:
            gen_kwargs["overwrite_edited"] = payload.overwrite_edited
        if "scope_mode" in sig.parameters:
            gen_kwargs["scope_mode"] = payload.scope_mode
        if "chapter_id" in sig.parameters:
            gen_kwargs["chapter_id"] = payload.chapter_id
        if "chapter_ids" in sig.parameters:
            gen_kwargs["chapter_ids"] = payload.chapter_ids
        if "document_id" in sig.parameters:
            gen_kwargs["document_id"] = payload.document_id
        dto = await summary_service.generate_or_update_summary(**gen_kwargs)
    except (CourseNotFoundError, SummaryCourseNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except EditedSummaryOverwriteConfirmationError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except (NoEmbeddedDocumentsError, InvalidSummaryScopeError, CourseSummaryValidationError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except QuotaExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Daily AI summarization quota limit reached.",
        ) from exc
    except QuotaServiceUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Quota service temporarily unavailable (fail-closed).",
        ) from exc
    except GeminiRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Google Gemini rate limit reached. Please try again shortly.",
        ) from exc
    except GeminiCircuitOpenError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI service circuit breaker open due to high upstream failure rate.",
        ) from exc
    except GeminiTimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="AI generation timed out. Please try again.",
        ) from exc
    except CourseSummaryError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc
    finally:
        if lock_acquired and redis_client is not None:
            try:
                await redis_client.delete(lock_key)
            except Exception as exc:
                logging.getLogger("edusense.api.courses").warning(
                    "Failed to release summary lock for course=%s: %s", course_id, exc
                )

    return CourseSummaryResponse(
        success=True,
        data=_to_summary_data(dto),
        scoped_summary=getattr(summary_service, "last_scoped_summary", None),
        message="Course summary generated successfully.",
    )


@router.get(
    "/{course_id}/summaries",
    response_model=CourseScopedSummaryListResponse,
    status_code=status.HTTP_200_OK,
    summary="List course-scoped progress summaries (cluster & outline, 0 AI tokens)",
)
async def list_course_scoped_summaries(
    course_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    doc_summary_service: Annotated[SummaryService, Depends(get_summary_service)],
    scope_mode: str | None = Query(
        default=None,
        description="Optional filter ('chapter_cluster', 'document_outline', or 'chapter_current')",
    ),
) -> CourseScopedSummaryListResponse:
    """List saved progress-based summaries ('chapter_cluster', 'document_outline') for a course."""
    try:
        items = await doc_summary_service.list_course_summaries(
            user_id=current_user.id,
            course_id=course_id,
            scope_mode=scope_mode,
        )
    except SummaryNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        ) from exc

    return CourseScopedSummaryListResponse(
        success=True,
        data=items,
        message="Course scoped summaries retrieved successfully.",
    )


@router.patch(
    "/{course_id}/summary",
    response_model=CourseSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Update course-level summary overview inline (0 AI tokens)",
)
async def update_course_summary(
    course_id: uuid.UUID,
    payload: SummaryContentUpdateRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    summary_service: Annotated[CourseSummaryService, Depends(get_course_summary_service)],
    chapter_read_service: Annotated[ChapterService, Depends(get_chapter_read_service)],
) -> CourseSummaryResponse:
    """Overwrite course-level summary overview Markdown directly and set is_edited=true."""
    try:
        dto = await summary_service.update_overview(
            user_id=current_user.id,
            course_id=course_id,
            content=payload.content,
        )
        syllabus_meta = await chapter_read_service.get_course_syllabus_metadata(
            user_id=current_user.id,
            course_id=course_id,
        )
    except (
        CourseNotFoundError,
        SummaryCourseNotFoundError,
        CourseSummaryNotFoundError,
        ChapterCourseNotFoundError,
    ) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except CourseSummaryValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    return CourseSummaryResponse(
        success=True,
        data=_to_summary_data(
            dto,
            has_syllabus=syllabus_meta.has_syllabus,
            reference_mode=syllabus_meta.reference_mode,
            syllabus_status_message=syllabus_meta.syllabus_status_message,
        ),
        has_syllabus=syllabus_meta.has_syllabus,
        reference_mode=syllabus_meta.reference_mode,
        syllabus_status_message=syllabus_meta.syllabus_status_message,
        message="Course summary updated successfully.",
    )


@router.get(
    "/{course_id}/chapters",
    response_model=CourseChapterListResponse,
    status_code=status.HTTP_200_OK,
    summary="List course chapters (0 AI tokens)",
)
async def list_course_chapters(
    course_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    chapter_read_service: Annotated[ChapterService, Depends(get_chapter_read_service)],
) -> CourseChapterListResponse:
    """Read pre-cached course chapters ordered by chapter_index ASC without invoking AI."""
    try:
        items, meta = await chapter_read_service.list_chapters(
            user_id=current_user.id,
            course_id=course_id,
        )
    except ChapterCourseNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        ) from exc

    return CourseChapterListResponse(
        success=True,
        data=CourseChapterListData(
            items=[
                ChapterListItemData(
                    id=ch.id,
                    chapter_index=ch.chapter_index,
                    title=ch.title,
                    short_description=ch.short_description,
                    source_document_id=ch.source_document_id,
                    start_page=ch.start_page,
                    end_page=ch.end_page,
                    source_mode=ch.source_mode,
                    status=ch.status,
                    is_edited=bool(getattr(ch, "is_edited", False)),
                    confidence_score=getattr(ch, "confidence_score", None),
                    confidence_level=getattr(ch, "confidence_level", None),
                    confidence_breakdown=getattr(ch, "confidence_breakdown", None),
                    updated_at=ch.updated_at,
                )
                for ch in items
            ],
            total=len(items),
            has_syllabus=meta.has_syllabus,
            reference_mode=meta.reference_mode,
            syllabus_status_message=meta.syllabus_status_message,
        ),
        message="Course chapters retrieved successfully.",
    )


@router.get(
    "/{course_id}/chapters/{chapter_id}",
    response_model=CourseChapterDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Get cached chapter detail (0 AI tokens)",
)
async def get_course_chapter_detail(
    course_id: uuid.UUID,
    chapter_id: str,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    chapter_read_service: Annotated[ChapterService, Depends(get_chapter_read_service)],
) -> CourseChapterDetailResponse:
    """Read cached chapter summary, topics, and concepts by chapter UUID or chapter_index."""
    try:
        detail = await chapter_read_service.get_chapter_detail(
            user_id=current_user.id,
            course_id=course_id,
            chapter_identifier=chapter_id,
        )
    except (ChapterCourseNotFoundError, ChapterNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    return CourseChapterDetailResponse(
        success=True,
        data=ChapterDetailData(
            id=detail.id,
            course_id=detail.course_id,
            course_title=detail.course_title,
            chapter_index=detail.chapter_index,
            title=detail.title,
            short_description=detail.short_description,
            detailed_summary=detail.detailed_summary,
            content=detail.detailed_summary,
            is_edited=bool(getattr(detail, "is_edited", False)),
            key_topics=detail.key_topics,
            key_concepts=detail.key_concepts,
            source_document_id=detail.source_document_id,
            start_page=detail.start_page,
            end_page=detail.end_page,
            start_chunk_index=detail.start_chunk_index,
            end_chunk_index=detail.end_chunk_index,
            source_mode=detail.source_mode,
            status=detail.status,
            confidence_score=getattr(detail, "confidence_score", None),
            confidence_level=getattr(detail, "confidence_level", None),
            confidence_breakdown=getattr(detail, "confidence_breakdown", None),
            created_at=detail.created_at,
            updated_at=detail.updated_at,
        ),
        message="Chapter detail retrieved successfully.",
    )


@router.patch(
    "/{course_id}/chapters/{chapter_id}/summary",
    response_model=CourseChapterDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Update cached chapter summary inline (0 AI tokens)",
)
async def update_course_chapter_summary(
    course_id: uuid.UUID,
    chapter_id: str,
    payload: SummaryContentUpdateRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    chapter_edit_service: Annotated[ChapterService, Depends(get_chapter_edit_service)],
) -> CourseChapterDetailResponse:
    """Overwrite cached chapter summary Markdown directly and mark is_edited=true."""
    try:
        detail = await chapter_edit_service.update_chapter_summary(
            user_id=current_user.id,
            course_id=course_id,
            chapter_identifier=chapter_id,
            content=payload.content,
        )
    except (ChapterCourseNotFoundError, ChapterNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except ChapterValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    return CourseChapterDetailResponse(
        success=True,
        data=ChapterDetailData(
            id=detail.id,
            course_id=detail.course_id,
            course_title=detail.course_title,
            chapter_index=detail.chapter_index,
            title=detail.title,
            short_description=detail.short_description,
            detailed_summary=detail.detailed_summary,
            content=detail.detailed_summary,
            is_edited=bool(getattr(detail, "is_edited", True)),
            key_topics=detail.key_topics,
            key_concepts=detail.key_concepts,
            source_document_id=detail.source_document_id,
            start_page=detail.start_page,
            end_page=detail.end_page,
            start_chunk_index=detail.start_chunk_index,
            end_chunk_index=detail.end_chunk_index,
            source_mode=detail.source_mode,
            status=detail.status,
            confidence_score=getattr(detail, "confidence_score", None),
            confidence_level=getattr(detail, "confidence_level", None),
            confidence_breakdown=getattr(detail, "confidence_breakdown", None),
            created_at=detail.created_at,
            updated_at=detail.updated_at,
        ),
        message="Chapter summary updated successfully.",
    )


@router.post(
    "/{course_id}/chapters/{chapter_id}/summary",
    response_model=CourseChapterDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Summarize or regenerate a single chapter ('chapter_current')",
)
async def summarize_course_chapter(
    course_id: uuid.UUID,
    chapter_id: str,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    chapter_service: Annotated[ChapterService, Depends(get_chapter_service)],
    payload: ChapterSummarizeRequest | None = None,
) -> CourseChapterDetailResponse:
    """Generate the single active exam-focused summary for the selected chapter only."""
    try:
        detail = await chapter_service.summarize_single_chapter(
            user_id=current_user.id,
            course_id=course_id,
            chapter_identifier=chapter_id,
            plan_code=current_user.current_plan_code or "free",
            overwrite_edited=bool(payload.overwrite_edited) if payload else False,
        )
    except (ChapterCourseNotFoundError, ChapterNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except EditedSummaryOverwriteConfirmationError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except EmptyDocumentError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except QuotaExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Daily AI summarization quota limit reached.",
        ) from exc
    except QuotaServiceUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Quota service temporarily unavailable (fail-closed).",
        ) from exc
    except GeminiRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Google Gemini rate limit reached. Please try again shortly.",
        ) from exc
    except GeminiCircuitOpenError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI service circuit breaker open due to high upstream failure rate.",
        ) from exc
    except GeminiTimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="AI generation timed out. Please try again.",
        ) from exc
    except ChapterServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc

    return CourseChapterDetailResponse(
        success=True,
        data=ChapterDetailData(
            id=detail.id,
            course_id=detail.course_id,
            course_title=detail.course_title,
            chapter_index=detail.chapter_index,
            title=detail.title,
            short_description=detail.short_description,
            detailed_summary=detail.detailed_summary,
            content=detail.detailed_summary,
            is_edited=bool(getattr(detail, "is_edited", False)),
            key_topics=detail.key_topics,
            key_concepts=detail.key_concepts,
            source_document_id=detail.source_document_id,
            start_page=detail.start_page,
            end_page=detail.end_page,
            start_chunk_index=detail.start_chunk_index,
            end_chunk_index=detail.end_chunk_index,
            source_mode=detail.source_mode,
            status=detail.status,
            confidence_score=getattr(detail, "confidence_score", None),
            confidence_level=getattr(detail, "confidence_level", None),
            confidence_breakdown=getattr(detail, "confidence_breakdown", None),
            created_at=detail.created_at,
            updated_at=detail.updated_at,
        ),
        message="Chapter summary generated successfully.",
    )

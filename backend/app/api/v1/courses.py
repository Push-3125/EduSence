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
    ChapterValidationError,
    CourseSyllabusMetadataDTO,
    get_chapter_read_service,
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
    CourseChapterNotFoundError,
    CourseSummaryDTO,
    CourseSummaryError,
    CourseSummaryNotFoundError,
    CourseSummaryService,
    CourseSummaryValidationError,
    EditedSummaryOverwriteRequiredError,
    InvalidSummaryScopeError,
    NoEmbeddedDocumentsError,
    SummarySessionNotFoundError,
    get_course_summary_service,
)
from app.services.course_summary_service import (
    CourseNotFoundError as SummaryCourseNotFoundError,
)
from app.services.quota_service import (
    QuotaExceededError,
    QuotaServiceUnavailableError,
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
    """Payload schema for progress-scoped course summarization (YC 4)."""

    force_refresh: bool = Field(
        default=True,
        description="Whether to force regeneration of summary even if one already exists",
    )
    summary_scope_mode: str = Field(
        default="document_outline",
        description=(
            "Progress scope mode: 'chapter_current', 'chapter_cluster', or 'document_outline'. "
            "Full-document summarization is removed."
        ),
    )
    chapter_id: uuid.UUID | None = Field(
        default=None,
        description="Target chapter UUID when summary_scope_mode='chapter_current'",
    )
    chapter_ids: list[uuid.UUID] | None = Field(
        default=None,
        description="Target chapter UUIDs when summary_scope_mode='chapter_cluster'",
    )
    confirm_overwrite: bool = Field(
        default=False,
        description="Set True to confirm overwriting a hand-edited (is_edited=True) chapter summary",
    )
    reuse_existing_chapters: bool = Field(
        default=True,
        description=(
            "When re-summarizing document_outline: True keeps previously summarized chapters in DB intact "
            "while new chapters stay as skeletons; False resets old chapter summaries back to skeletons."
        ),
    )


class SummaryInlineEditRequest(BaseModel):
    """Payload schema for inline summary editing (YC 1)."""

    content: str = Field(..., min_length=1, description="Updated Markdown/plain-text summary content")
    title: str | None = Field(default=None, max_length=255, description="Optional updated session title")
    scope_mode: str = Field(
        default="document_outline",
        description="Target scope for course summary inline edit: 'document_outline' or 'chapter_cluster'",
    )


class SummarySessionCreateRequest(BaseModel):
    """Payload schema for creating a document-scoped summary session."""

    document_ids: list[uuid.UUID] = Field(
        ...,
        min_length=1,
        description="Selected embedded document UUIDs defining this session's scope",
    )
    summary_scope_mode: str = Field(
        default="document_outline",
        description="YC 4 progress scope mode: 'chapter_current', 'chapter_cluster', or 'document_outline'",
    )
    title: str | None = Field(
        default=None,
        max_length=255,
        description="Optional custom title for the summary session",
    )
    chapter_id: uuid.UUID | None = Field(
        default=None,
        description="Target chapter UUID when summary_scope_mode='chapter_current'",
    )
    chapter_ids: list[uuid.UUID] | None = Field(
        default=None,
        description="Target chapter UUIDs when summary_scope_mode='chapter_cluster'",
    )
    confirm_overwrite: bool = Field(
        default=False,
        description="Set True to confirm overwriting an edited chapter summary",
    )


class SummarySessionRerunRequest(BaseModel):
    """Payload schema for re-running or switching YC 4 scope mode inside an existing session."""

    summary_scope_mode: str | None = Field(
        default=None,
        description="YC 4 progress scope mode: 'chapter_current', 'chapter_cluster', or 'document_outline'",
    )
    document_ids: list[uuid.UUID] | None = Field(
        default=None,
        description="Optional updated selected embedded document UUIDs for this session",
    )
    title: str | None = Field(default=None, max_length=255)
    chapter_id: uuid.UUID | None = Field(default=None)
    chapter_ids: list[uuid.UUID] | None = Field(default=None)
    confirm_overwrite: bool = Field(
        default=False,
        description="Set True to confirm overwriting a hand-edited session or chapter summary",
    )


class SummarySessionData(BaseModel):
    """Data payload representing a single document-scoped summary session."""

    id: uuid.UUID
    course_id: uuid.UUID
    title: str
    selected_document_ids: list[str] = Field(default_factory=list)
    selected_document_titles: list[str] = Field(default_factory=list)
    summary_scope_mode: str = "document_outline"
    chapter_id: uuid.UUID | None = None
    chapter_ids: list[str] = Field(default_factory=list)
    overview: str
    chapters: list[dict[str, Any]] = Field(default_factory=list)
    key_concepts: list[dict[str, Any]] = Field(default_factory=list)
    status: str = "completed"
    model_name: str | None = None
    is_edited: bool = False
    clo_ids: list[str] = Field(default_factory=list)
    clo_codes: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class SummarySessionResponse(BaseModel):
    """Standardized API response envelope for a single summary session."""

    success: bool = True
    data: SummarySessionData
    message: str = "Summary session operation successful."


class SummarySessionListData(BaseModel):
    """Data payload for listing all summary sessions of a course."""

    items: list[SummarySessionData]
    total: int


class SummarySessionListResponse(BaseModel):
    """Standardized API response envelope for summary sessions list."""

    success: bool = True
    data: SummarySessionListData
    message: str = "Summary sessions retrieved successfully."


class ChapterSummarizeRequest(BaseModel):
    """Payload schema for summarizing/re-summarizing a single chapter (YC 4)."""

    confirm_overwrite: bool = Field(
        default=False,
        description="Must be True to overwrite an edited chapter summary (is_edited=True)",
    )


class CourseSummaryData(BaseModel):
    """Data payload representing a course summary and extracted chapters."""

    id: uuid.UUID
    course_id: uuid.UUID
    overview: str
    chapters: list[dict[str, Any]]
    key_concepts: list[dict[str, Any]]
    status: str
    source_document_ids: list[str]
    is_edited: bool = False
    clo_ids: list[str] = Field(default_factory=list)
    clo_codes: list[str] = Field(default_factory=list)
    summary_scope_mode: str = "document_outline"
    cluster_summary: dict[str, Any] | None = None
    has_syllabus: bool = False
    reference_mode: str = "content_driven"
    syllabus_status_message: str | None = None
    created_at: datetime
    updated_at: datetime


class CourseSummaryResponse(BaseModel):
    """Standardized API response envelope for course summary."""

    success: bool = True
    data: CourseSummaryData | None = None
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
    has_summary: bool = True
    clo_ids: list[str] = Field(default_factory=list)
    clo_codes: list[str] = Field(default_factory=list)
    summary_scope_mode: str = "chapter_current"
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
    key_topics: list[str]
    key_concepts: list[dict[str, Any]]
    source_document_id: uuid.UUID | None = None
    start_page: int | None = None
    end_page: int | None = None
    start_chunk_index: int | None = None
    end_chunk_index: int | None = None
    source_mode: str = "lecture_1to1"
    status: str = "ready"
    is_edited: bool = False
    has_summary: bool = True
    clo_ids: list[str] = Field(default_factory=list)
    clo_codes: list[str] = Field(default_factory=list)
    summary_scope_mode: str = "chapter_current"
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
        chapters=dto.chapters,
        key_concepts=dto.key_concepts,
        status=dto.status,
        source_document_ids=dto.source_document_ids,
        is_edited=bool(getattr(dto, "is_edited", False)),
        clo_ids=list(getattr(dto, "clo_ids", None) or []),
        clo_codes=list(getattr(dto, "clo_codes", None) or []),
        summary_scope_mode=str(getattr(dto, "summary_scope_mode", None) or "document_outline"),
        cluster_summary=getattr(dto, "cluster_summary", None),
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
    except CourseNotFoundError as exc:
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
    except CourseNotFoundError as exc:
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
    except CourseNotFoundError as exc:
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
    except CourseNotFoundError as exc:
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
    except CourseNotFoundError as exc:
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
        dto = await summary_service.generate_or_update_summary(
            user_id=current_user.id,
            course_id=course_id,
            plan_code=current_user.current_plan_code or "free",
            force_refresh=payload.force_refresh,
            summary_scope_mode=payload.summary_scope_mode,
            chapter_id=payload.chapter_id,
            chapter_ids=payload.chapter_ids,
            confirm_overwrite=payload.confirm_overwrite,
            reuse_existing_chapters=payload.reuse_existing_chapters,
        )
    except (CourseNotFoundError, SummaryCourseNotFoundError, CourseChapterNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidSummaryScopeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except EditedSummaryOverwriteRequiredError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except NoEmbeddedDocumentsError as exc:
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
        message="Course summary generated successfully.",
    )


@router.patch(
    "/{course_id}/summary",
    response_model=CourseSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Inline edit course-level summary overview (YC 1)",
)
async def update_course_summary_inline(
    course_id: uuid.UUID,
    payload: SummaryInlineEditRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    summary_service: Annotated[CourseSummaryService, Depends(get_course_summary_service)],
) -> CourseSummaryResponse:
    """Overwrite course summary overview directly and mark is_edited=True."""
    try:
        dto = await summary_service.update_course_summary_content(
            user_id=current_user.id,
            course_id=course_id,
            content=payload.content,
            scope_mode=payload.scope_mode,
        )
    except (CourseNotFoundError, SummaryCourseNotFoundError, CourseSummaryNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except CourseSummaryValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return CourseSummaryResponse(
        success=True,
        data=_to_summary_data(dto),
        message="Course summary updated successfully.",
    )


def _to_summary_session_data(dto: Any) -> SummarySessionData:
    return SummarySessionData(
        id=dto.id,
        course_id=dto.course_id,
        title=dto.title,
        selected_document_ids=list(dto.selected_document_ids or []),
        selected_document_titles=list(dto.selected_document_titles or []),
        summary_scope_mode=dto.summary_scope_mode,
        chapter_id=dto.chapter_id,
        chapter_ids=list(dto.chapter_ids or []),
        overview=dto.overview,
        chapters=list(dto.chapters or []),
        key_concepts=list(dto.key_concepts or []),
        status=dto.status,
        model_name=dto.model_name,
        is_edited=bool(dto.is_edited),
        clo_ids=list(dto.clo_ids or []),
        clo_codes=list(dto.clo_codes or []),
        created_at=dto.created_at,
        updated_at=dto.updated_at,
    )


@router.get(
    "/{course_id}/summary-sessions",
    response_model=SummarySessionListResponse,
    status_code=status.HTTP_200_OK,
    summary="List document-scoped summary sessions for a course",
)
async def list_summary_sessions(
    course_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    summary_service: Annotated[CourseSummaryService, Depends(get_course_summary_service)],
) -> SummarySessionListResponse:
    """List all summary sessions of a course ordered newest first."""
    try:
        items = await summary_service.list_summary_sessions(
            user_id=current_user.id,
            course_id=course_id,
        )
    except (CourseNotFoundError, SummaryCourseNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return SummarySessionListResponse(
        success=True,
        data=SummarySessionListData(
            items=[_to_summary_session_data(item) for item in items],
            total=len(items),
        ),
        message="Summary sessions retrieved successfully.",
    )


@router.post(
    "/{course_id}/summary-sessions",
    response_model=SummarySessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new document-scoped summary session (YC 4 + YC 5)",
)
async def create_summary_session(
    course_id: uuid.UUID,
    payload: SummarySessionCreateRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    summary_service: Annotated[CourseSummaryService, Depends(get_course_summary_service)],
) -> SummarySessionResponse:
    """Create a new summary session scoped strictly to selected documents and YC 4 mode."""
    try:
        dto = await summary_service.create_summary_session(
            user_id=current_user.id,
            course_id=course_id,
            document_ids=payload.document_ids,
            summary_scope_mode=payload.summary_scope_mode,
            title=payload.title,
            chapter_id=payload.chapter_id,
            chapter_ids=payload.chapter_ids,
            plan_code=current_user.current_plan_code or "free",
            confirm_overwrite=payload.confirm_overwrite,
        )
    except (CourseNotFoundError, SummaryCourseNotFoundError, CourseChapterNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except (CourseSummaryValidationError, InvalidSummaryScopeError, NoEmbeddedDocumentsError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except EditedSummaryOverwriteRequiredError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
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

    return SummarySessionResponse(
        success=True,
        data=_to_summary_session_data(dto),
        message="Summary session created successfully.",
    )


@router.post(
    "/{course_id}/summary-sessions/{session_id}/rerun",
    response_model=SummarySessionResponse,
    status_code=status.HTTP_200_OK,
    summary="Re-run or switch YC 4 progress mode inside an existing summary session",
)
async def rerun_summary_session(
    course_id: uuid.UUID,
    session_id: uuid.UUID,
    payload: SummarySessionRerunRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    summary_service: Annotated[CourseSummaryService, Depends(get_course_summary_service)],
) -> SummarySessionResponse:
    """Re-run summarization inside an existing session (preserving document scope & YC 4 overwrite guard)."""
    try:
        dto = await summary_service.rerun_summary_session(
            user_id=current_user.id,
            course_id=course_id,
            session_id=session_id,
            summary_scope_mode=payload.summary_scope_mode,
            document_ids=payload.document_ids,
            title=payload.title,
            chapter_id=payload.chapter_id,
            chapter_ids=payload.chapter_ids,
            plan_code=current_user.current_plan_code or "free",
            confirm_overwrite=payload.confirm_overwrite,
        )
    except (
        CourseNotFoundError,
        SummaryCourseNotFoundError,
        CourseChapterNotFoundError,
        SummarySessionNotFoundError,
    ) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except (CourseSummaryValidationError, InvalidSummaryScopeError, NoEmbeddedDocumentsError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except EditedSummaryOverwriteRequiredError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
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

    return SummarySessionResponse(
        success=True,
        data=_to_summary_session_data(dto),
        message="Summary session updated successfully.",
    )


@router.patch(
    "/{course_id}/summary-sessions/{session_id}",
    response_model=SummarySessionResponse,
    status_code=status.HTTP_200_OK,
    summary="Inline edit a summary session (YC 1)",
)
async def update_summary_session_inline(
    course_id: uuid.UUID,
    session_id: uuid.UUID,
    payload: SummaryInlineEditRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    summary_service: Annotated[CourseSummaryService, Depends(get_course_summary_service)],
) -> SummarySessionResponse:
    """Overwrite summary session content directly, set is_edited=True, and sync downstream."""
    try:
        dto = await summary_service.update_summary_session_inline(
            user_id=current_user.id,
            course_id=course_id,
            session_id=session_id,
            content=payload.content,
            title=payload.title,
        )
    except (CourseNotFoundError, SummaryCourseNotFoundError, SummarySessionNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except CourseSummaryValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return SummarySessionResponse(
        success=True,
        data=_to_summary_session_data(dto),
        message="Summary session edited successfully.",
    )


@router.delete(
    "/{course_id}/summary-sessions/{session_id}",
    response_model=CourseActionResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete a summary session",
)
async def delete_summary_session(
    course_id: uuid.UUID,
    session_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    summary_service: Annotated[CourseSummaryService, Depends(get_course_summary_service)],
) -> CourseActionResponse:
    """Delete a summary session strictly scoped to owner & course."""
    try:
        await summary_service.delete_summary_session(
            user_id=current_user.id,
            course_id=course_id,
            session_id=session_id,
        )
    except (CourseNotFoundError, SummaryCourseNotFoundError, SummarySessionNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return CourseActionResponse(
        success=True,
        message="Summary session deleted successfully.",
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
                    is_edited=ch.is_edited,
                    has_summary=ch.has_summary,
                    clo_ids=ch.clo_ids,
                    clo_codes=ch.clo_codes,
                    summary_scope_mode=ch.summary_scope_mode,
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
            key_topics=detail.key_topics,
            key_concepts=detail.key_concepts,
            source_document_id=detail.source_document_id,
            start_page=detail.start_page,
            end_page=detail.end_page,
            start_chunk_index=detail.start_chunk_index,
            end_chunk_index=detail.end_chunk_index,
            source_mode=detail.source_mode,
            status=detail.status,
            is_edited=detail.is_edited,
            clo_ids=detail.clo_ids,
            clo_codes=detail.clo_codes,
            summary_scope_mode=detail.summary_scope_mode,
            created_at=detail.created_at,
            updated_at=detail.updated_at,
        ),
        message="Chapter detail retrieved successfully.",
    )


@router.patch(
    "/{course_id}/chapters/{chapter_id}/summary",
    response_model=CourseChapterDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Inline edit a chapter summary (YC 1)",
)
async def update_chapter_summary_inline(
    course_id: uuid.UUID,
    chapter_id: str,
    payload: SummaryInlineEditRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    chapter_read_service: Annotated[ChapterService, Depends(get_chapter_read_service)],
) -> CourseChapterDetailResponse:
    """Directly overwrite chapter summary content, setting is_edited=True and updated_at=NOW()."""
    try:
        detail = await chapter_read_service.update_chapter_summary(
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
            status_code=status.HTTP_400_BAD_REQUEST,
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
            key_topics=detail.key_topics,
            key_concepts=detail.key_concepts,
            source_document_id=detail.source_document_id,
            start_page=detail.start_page,
            end_page=detail.end_page,
            start_chunk_index=detail.start_chunk_index,
            end_chunk_index=detail.end_chunk_index,
            source_mode=detail.source_mode,
            status=detail.status,
            is_edited=detail.is_edited,
            clo_ids=detail.clo_ids,
            clo_codes=detail.clo_codes,
            summary_scope_mode=detail.summary_scope_mode,
            created_at=detail.created_at,
            updated_at=detail.updated_at,
        ),
        message="Chapter summary updated successfully.",
    )


@router.post(
    "/{course_id}/chapters/{chapter_id}/summary",
    response_model=CourseChapterDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Summarize or re-summarize a single chapter (YC 4 chapter_current)",
)
async def generate_chapter_summary_current(
    course_id: uuid.UUID,
    chapter_id: str,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    summary_service: Annotated[CourseSummaryService, Depends(get_course_summary_service)],
    payload: ChapterSummarizeRequest | None = None,
) -> CourseChapterDetailResponse:
    """Summarize only the target chapter in fixed exam-review format, guarding is_edited=True."""
    try:
        detail = await summary_service.summarize_chapter_current(
            user_id=current_user.id,
            course_id=course_id,
            chapter_identifier=chapter_id,
            plan_code=current_user.current_plan_code or "free",
            confirm_overwrite=payload.confirm_overwrite if payload else False,
        )
    except (CourseNotFoundError, SummaryCourseNotFoundError, CourseChapterNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except EditedSummaryOverwriteRequiredError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except NoEmbeddedDocumentsError as exc:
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
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)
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
            key_topics=detail.key_topics,
            key_concepts=detail.key_concepts,
            source_document_id=detail.source_document_id,
            start_page=detail.start_page,
            end_page=detail.end_page,
            start_chunk_index=detail.start_chunk_index,
            end_chunk_index=detail.end_chunk_index,
            source_mode=detail.source_mode,
            status=detail.status,
            is_edited=detail.is_edited,
            clo_ids=detail.clo_ids,
            clo_codes=detail.clo_codes,
            summary_scope_mode=detail.summary_scope_mode,
            created_at=detail.created_at,
            updated_at=detail.updated_at,
        ),
        message="Chapter summary generated successfully.",
    )

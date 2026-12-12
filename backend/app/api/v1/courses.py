"""Courses CRUD API router for academic study management (US 2.5)."""

import logging
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.errors import (
    GeminiCircuitOpenError,
    GeminiRateLimitError,
    GeminiTimeoutError,
)
from app.core.security import get_current_active_user
from app.schemas.courses import (
    ChapterDetailData,
    ChapterListItemData,
    ChapterSummarizeRequest,
    ChapterSummaryUpdateRequest,
    CourseActionResponse,
    CourseChapterDetailResponse,
    CourseChapterListData,
    CourseChapterListResponse,
    CourseCreateRequest,
    CourseData,
    CourseListData,
    CourseListResponse,
    CourseResponse,
    CourseSummaryData,
    CourseSummaryRequest,
    CourseSummaryResponse,
    CourseSummaryUpdateRequest,
    CourseUpdateRequest,
)
from app.services.auth_service import UserDTO
from app.services.chapter_service import (
    ChapterAlreadyGeneratingError,
    ChapterCourseNotFoundError,
    ChapterEditedConflictError,
    ChapterGroundingError,
    ChapterLockTimeoutError,
    ChapterNotFoundError,
    ChapterService,
    ChapterServiceError,
    CourseSyllabusMetadataDTO,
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
    CourseSummaryDTO,
    CourseSummaryEditedConflictError,
    CourseSummaryError,
    CourseSummaryGroundingError,
    CourseSummaryLockConflictError,
    CourseSummaryService,
    InvalidCourseSummaryScopeModeError,
    NoEmbeddedDocumentsError,
    get_course_summary_service,
)
from app.services.quota_service import (
    QuotaExceededError,
    QuotaServiceUnavailableError,
)

logger = logging.getLogger("edusense.api.courses")

router = APIRouter(prefix="/api/v1/courses", tags=["courses"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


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
        final_exam_prompted_at=getattr(dto, "final_exam_prompted_at", None),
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
        summary_scope_mode=getattr(dto, "summary_scope_mode", None) or "document_outline",
        has_syllabus=has_syllabus,
        reference_mode=reference_mode,
        syllabus_status_message=syllabus_status_message,
        created_at=dto.created_at,
        updated_at=dto.updated_at,
    )


def _to_chapter_detail_data(detail: Any) -> ChapterDetailData:
    """Map ChapterDetailDTO to ChapterDetailData preserving accurate has_summary (Audit #30)."""
    return ChapterDetailData(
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
        is_edited=bool(getattr(detail, "is_edited", False)),
        has_summary=bool(getattr(detail, "has_summary", False)),
        clo_ids=list(getattr(detail, "clo_ids", None) or []),
        summary_scope_mode=getattr(detail, "summary_scope_mode", None) or "chapter_current",
        created_at=detail.created_at,
        updated_at=detail.updated_at,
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
            plan_code=current_user.current_plan_code or "free",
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
            plan_code=current_user.current_plan_code or "free",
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
            plan_code=current_user.current_plan_code or "free",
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
    "/{course_id}/final-exam-prompt/ack",
    response_model=CourseResponse,
    status_code=status.HTTP_200_OK,
    summary="Acknowledge one-time final summary exam prompt (BS-06 / Mục 3.3)",
)
async def acknowledge_final_exam_prompt(
    course_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    course_service: Annotated[CourseService, Depends(get_course_service)],
) -> CourseResponse:
    """Record final_exam_prompted_at once so the final-exam modal is shown only once."""
    try:
        dto = await course_service.acknowledge_final_exam_prompt(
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
        message="Final exam prompt acknowledged.",
    )


@router.post(
    "/{course_id}/summary",
    response_model=CourseSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate or update scoped course-level summary (YC 4)",
)
async def generate_course_summary(
    course_id: uuid.UUID,
    payload: CourseSummaryRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    summary_service: Annotated[CourseSummaryService, Depends(get_course_summary_service)],
) -> CourseSummaryResponse:
    """Generate scoped course summary (tenant-safe Redis lock managed inside CourseSummaryService, Audit #38)."""
    try:
        dto = await summary_service.generate_or_update_summary(
            user_id=current_user.id,
            course_id=course_id,
            plan_code=current_user.current_plan_code or "free",
            force_refresh=payload.force_refresh,
            summary_scope_mode=payload.summary_scope_mode,
            chapter_ids=payload.chapter_ids,
            confirm_overwrite=payload.confirm_overwrite,
        )
    except CourseNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except (NoEmbeddedDocumentsError, InvalidCourseSummaryScopeModeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except (CourseSummaryLockConflictError, CourseSummaryEditedConflictError, ChapterLockTimeoutError) as exc:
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
    except CourseSummaryGroundingError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    except CourseSummaryError as exc:
        logger.exception("Course summary generation failed for course %s: %s", course_id, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate course summary. Please try again later.",
        ) from exc

    return CourseSummaryResponse(
        success=True,
        data=_to_summary_data(dto),
        message="Course summary generated successfully.",
    )


@router.patch(
    "/{course_id}/summary",
    response_model=CourseSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Inline edit course-level summary (YC 1)",
)
async def edit_course_summary(
    course_id: uuid.UUID,
    payload: CourseSummaryUpdateRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    summary_service: Annotated[CourseSummaryService, Depends(get_course_summary_service)],
) -> CourseSummaryResponse:
    """Directly edit course summary content and mark is_edited=True."""
    try:
        dto = await summary_service.edit_course_summary(
            user_id=current_user.id,
            course_id=course_id,
            overview=payload.overview,
            chapters=payload.chapters,
            key_concepts=payload.key_concepts,
        )
    except CourseNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except CourseSummaryError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return CourseSummaryResponse(
        success=True,
        data=_to_summary_data(dto),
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
                    is_edited=ch.is_edited,
                    has_summary=ch.has_summary,
                    clo_ids=ch.clo_ids,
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
        data=_to_chapter_detail_data(detail),
        message="Chapter detail retrieved successfully.",
    )


@router.post(
    "/{course_id}/chapters/{chapter_id}/summarize",
    response_model=CourseChapterDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Summarize a single chapter on demand (QĐ #8 Phương án A, YC 4 & YC 5)",
)
async def summarize_course_chapter(
    course_id: uuid.UUID,
    chapter_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    chapter_service: Annotated[ChapterService, Depends(get_chapter_service)],
    payload: ChapterSummarizeRequest | None = None,
) -> CourseChapterDetailResponse:
    """Trigger on-demand AI summarization for a chapter (409 if manually edited without confirm_overwrite)."""
    try:
        detail = await chapter_service.summarize_chapter(
            user_id=current_user.id,
            course_id=course_id,
            chapter_id=chapter_id,
            plan_code=current_user.current_plan_code or "free",
            confirm_overwrite=bool(payload.confirm_overwrite) if payload else False,
        )
    except (ChapterCourseNotFoundError, ChapterNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except (ChapterEditedConflictError, ChapterLockTimeoutError, ChapterAlreadyGeneratingError) as exc:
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
    except ChapterGroundingError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    except ChapterServiceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return CourseChapterDetailResponse(
        success=True,
        data=_to_chapter_detail_data(detail),
        message="Chapter summarized successfully.",
    )


@router.patch(
    "/{course_id}/chapters/{chapter_id}/summary",
    response_model=CourseChapterDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Inline edit a chapter summary (YC 1)",
)
@router.patch(
    "/{course_id}/chapters/{chapter_id}",
    response_model=CourseChapterDetailResponse,
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
async def edit_course_chapter_summary(
    course_id: uuid.UUID,
    chapter_id: uuid.UUID,
    payload: ChapterSummaryUpdateRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    chapter_service: Annotated[ChapterService, Depends(get_chapter_service)],
) -> CourseChapterDetailResponse:
    """Directly edit chapter summary fields and mark is_edited=True."""
    try:
        detail = await chapter_service.edit_chapter_summary(
            user_id=current_user.id,
            course_id=course_id,
            chapter_id=chapter_id,
            title=payload.title,
            short_description=payload.short_description,
            detailed_summary=payload.detailed_summary,
            key_topics=payload.key_topics,
            key_concepts=payload.key_concepts,
        )
    except (ChapterCourseNotFoundError, ChapterNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ChapterLockTimeoutError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ChapterGroundingError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    except ChapterServiceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return CourseChapterDetailResponse(
        success=True,
        data=_to_chapter_detail_data(detail),
        message="Chapter summary updated successfully.",
    )

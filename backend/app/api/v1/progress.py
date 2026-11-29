"""Academic Progress & Analytics API router (TASK-M5-07 / US 2.17, 2.18).

Adheres strictly to:
- Invariant 2: Router stays thin; delegates all logic to ProgressService. Never imports repositories.
- Invariant 6: Strict tenant isolation (all operations scoped to authenticated user_id).
- Standard Envelope: { success: true, data: ..., message: ... } for all successful responses.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.core.security import get_current_active_user
from app.services.auth_service import UserDTO
from app.services.progress_service import (
    CourseNotFoundError,
    CourseProgressDTO,
    DashboardProgressDTO,
    ProgressService,
    get_progress_service,
)
from app.services.weakness_service import (
    CourseWeaknessAnalysisDTO,
    StudyPlanBoostResultDTO,
    WeaknessCourseNotFoundError,
    WeaknessProfileDTO,
    WeaknessService,
    get_weakness_service,
)

router = APIRouter(prefix="/api/v1/progress", tags=["progress"])


# ---------------------------------------------------------------------------
# Response Schemas
# ---------------------------------------------------------------------------


class CourseProgressResponseData(BaseModel):
    """Payload schema for an individual course progress report."""

    course_id: uuid.UUID = Field(..., description="Course UUID")
    course_name: str = Field(..., description="Course name")
    course_code: str = Field(..., description="Course code or empty string")
    assignments_total: int = Field(..., description="Total assignments count")
    assignments_completed: int = Field(..., description="Completed assignments count")
    study_items_total: int = Field(..., description="Total study plan items count")
    study_items_completed: int = Field(..., description="Completed study plan items count")
    progress_percent: float = Field(..., description="Completion percentage between 0 and 100")
    risk_status: str = Field(..., description="Risk category: on_track, at_risk, overdue")
    last_calculated_at: datetime = Field(..., description="Timestamp of calculation")


class DashboardProgressResponseData(BaseModel):
    """Payload schema for aggregated academic progress dashboard."""

    total_courses: int = Field(..., description="Total active courses count")
    overall_progress_percent: float = Field(..., description="Average completion percentage")
    on_track_count: int = Field(..., description="Count of courses on track")
    at_risk_count: int = Field(..., description="Count of courses at risk")
    overdue_count: int = Field(..., description="Count of courses with overdue items")
    courses: list[CourseProgressResponseData] = Field(..., description="List of course progress details")
    upcoming_urgent_deadlines: int = Field(..., description="Count of urgent pending items within 7 days")


class CourseProgressResponse(BaseModel):
    """Standard envelope response for a single course progress."""

    success: bool = True
    data: CourseProgressResponseData
    message: str = "Course progress retrieved successfully."


class CourseProgressListResponse(BaseModel):
    """Standard envelope response for listing course progress items."""

    success: bool = True
    data: list[CourseProgressResponseData]
    message: str = "Courses progress retrieved successfully."


class DashboardProgressResponse(BaseModel):
    """Standard envelope response for aggregated dashboard analytics."""

    success: bool = True
    data: DashboardProgressResponseData
    message: str = "Academic progress dashboard retrieved successfully."


# ---------------------------------------------------------------------------
# Helper serialization functions
# ---------------------------------------------------------------------------


def _to_course_progress_data(dto: CourseProgressDTO) -> CourseProgressResponseData:
    return CourseProgressResponseData(
        course_id=dto.course_id,
        course_name=dto.course_name,
        course_code=dto.course_code,
        assignments_total=dto.assignments_total,
        assignments_completed=dto.assignments_completed,
        study_items_total=dto.study_items_total,
        study_items_completed=dto.study_items_completed,
        progress_percent=dto.progress_percent,
        risk_status=dto.risk_status,
        last_calculated_at=dto.last_calculated_at,
    )


def _to_dashboard_data(dto: DashboardProgressDTO) -> DashboardProgressResponseData:
    return DashboardProgressResponseData(
        total_courses=dto.total_courses,
        overall_progress_percent=dto.overall_progress_percent,
        on_track_count=dto.on_track_count,
        at_risk_count=dto.at_risk_count,
        overdue_count=dto.overdue_count,
        courses=[_to_course_progress_data(c) for c in dto.courses],
        upcoming_urgent_deadlines=dto.upcoming_urgent_deadlines,
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get(
    "/dashboard",
    response_model=DashboardProgressResponse,
    status_code=status.HTTP_200_OK,
)
async def get_dashboard(
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    progress_service: Annotated[ProgressService, Depends(get_progress_service)],
) -> DashboardProgressResponse:
    """Retrieve the full aggregated academic progress dashboard for the authenticated student."""
    dto = await progress_service.get_dashboard(user_id=current_user.id)
    return DashboardProgressResponse(
        success=True,
        data=_to_dashboard_data(dto),
        message="Academic progress dashboard retrieved successfully.",
    )


@router.get(
    "/courses",
    response_model=CourseProgressListResponse,
    status_code=status.HTTP_200_OK,
)
async def list_course_progress(
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    progress_service: Annotated[ProgressService, Depends(get_progress_service)],
) -> CourseProgressListResponse:
    """List calculated academic progress for all courses owned by the authenticated student."""
    items = await progress_service.list_course_progress(user_id=current_user.id)
    return CourseProgressListResponse(
        success=True,
        data=[_to_course_progress_data(i) for i in items],
        message="Courses progress retrieved successfully.",
    )


@router.get(
    "/courses/{course_id}",
    response_model=CourseProgressResponse,
    status_code=status.HTTP_200_OK,
)
async def get_course_progress(
    course_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    progress_service: Annotated[ProgressService, Depends(get_progress_service)],
) -> CourseProgressResponse:
    """Retrieve progress metrics for a specific course verifying ownership."""
    try:
        dto = await progress_service.get_course_progress(
            user_id=current_user.id, course_id=course_id
        )
    except CourseNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        ) from exc

    return CourseProgressResponse(
        success=True,
        data=_to_course_progress_data(dto),
        message="Course progress retrieved successfully.",
    )


@router.post(
    "/recalculate",
    response_model=CourseProgressListResponse,
    status_code=status.HTTP_200_OK,
)
async def recalculate_progress(
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    progress_service: Annotated[ProgressService, Depends(get_progress_service)],
) -> CourseProgressListResponse:
    """Trigger recalculation and persist progress for all active courses."""
    items = await progress_service.recalculate_all_progress(user_id=current_user.id)
    return CourseProgressListResponse(
        success=True,
        data=[_to_course_progress_data(i) for i in items],
        message="Academic progress recalculated successfully.",
    )


# ---------------------------------------------------------------------------
# YC 9: Weakness Profiling & Study Plan Boost Endpoints
# ---------------------------------------------------------------------------


class WeaknessProfileData(BaseModel):
    course_id: uuid.UUID
    target_type: str
    chapter_id: uuid.UUID | None = None
    clo_id: uuid.UUID | None = None
    topic_name: str
    weighted_score: float
    weighted_score_pct: float
    questions_answered: int
    is_weak: bool
    priority_rank: int | None = None
    last_attempt_at: datetime | None = None
    summary_url: str
    practice_url: str


class CourseWeaknessAnalysisData(BaseModel):
    course_id: uuid.UUID
    course_name: str
    weak_chapters: list[WeaknessProfileData]
    weak_clos: list[WeaknessProfileData]
    all_profiles: list[WeaknessProfileData]
    recommended_practice_url: str | None = None
    remediation_summary: str | None = None


class WeaknessListResponse(BaseModel):
    success: bool = True
    data: list[CourseWeaknessAnalysisData]
    message: str = "Weakness analysis retrieved successfully."


class StudyPlanBoostData(BaseModel):
    study_plan_id: uuid.UUID | None = None
    items_added: int
    added_titles: list[str] = Field(default_factory=list)


class StudyPlanBoostResponse(BaseModel):
    success: bool = True
    data: StudyPlanBoostData
    message: str = "Study plan updated with priority weak topics."


def _to_weakness_profile_data(dto: WeaknessProfileDTO) -> WeaknessProfileData:
    return WeaknessProfileData(
        course_id=dto.course_id,
        target_type=dto.target_type,
        chapter_id=dto.chapter_id,
        clo_id=dto.clo_id,
        topic_name=dto.topic_name,
        weighted_score=dto.weighted_score,
        weighted_score_pct=dto.weighted_score_pct,
        questions_answered=dto.questions_answered,
        is_weak=dto.is_weak,
        priority_rank=dto.priority_rank,
        last_attempt_at=dto.last_attempt_at,
        summary_url=dto.summary_url,
        practice_url=dto.practice_url,
    )


def _to_course_weakness_data(dto: CourseWeaknessAnalysisDTO) -> CourseWeaknessAnalysisData:
    return CourseWeaknessAnalysisData(
        course_id=dto.course_id,
        course_name=dto.course_name,
        weak_chapters=[_to_weakness_profile_data(i) for i in dto.weak_chapters],
        weak_clos=[_to_weakness_profile_data(i) for i in dto.weak_clos],
        all_profiles=[_to_weakness_profile_data(i) for i in dto.all_profiles],
        recommended_practice_url=dto.recommended_practice_url,
        remediation_summary=dto.remediation_summary,
    )


@router.get(
    "/weaknesses",
    response_model=WeaknessListResponse,
    status_code=status.HTTP_200_OK,
    summary="Get prioritized weak chapters/CLOs & 70/30 remediation plan (YC 9)",
)
async def get_weaknesses(
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    weakness_service: Annotated[WeaknessService, Depends(get_weakness_service)],
    course_id: Annotated[uuid.UUID | None, Query(description="Optional course UUID filter")] = None,
) -> WeaknessListResponse:
    """Recalculate and return prioritized weakness profiles scoped strictly to current_user."""
    try:
        items = await weakness_service.list_all_course_weaknesses(
            user_id=current_user.id,
            course_id=course_id,
        )
    except WeaknessCourseNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        ) from exc

    return WeaknessListResponse(
        success=True,
        data=[_to_course_weakness_data(i) for i in items],
        message="Weakness analysis retrieved successfully.",
    )


@router.post(
    "/weaknesses/{course_id}/sync-study-plan",
    response_model=StudyPlanBoostResponse,
    status_code=status.HTTP_200_OK,
    summary="Push weak chapters/CLOs of a course to the top of active Study Plan (YC 9)",
)
async def sync_weaknesses_to_study_plan(
    course_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    weakness_service: Annotated[WeaknessService, Depends(get_weakness_service)],
) -> StudyPlanBoostResponse:
    """Recalculate course weaknesses and insert priority remediation items at top of active Study Plan."""
    try:
        boost: StudyPlanBoostResultDTO = (
            await weakness_service.boost_study_plan_with_weaknesses(
                user_id=current_user.id,
                course_id=course_id,
            )
        )
    except WeaknessCourseNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        ) from exc

    return StudyPlanBoostResponse(
        success=True,
        data=StudyPlanBoostData(
            study_plan_id=boost.study_plan_id,
            items_added=boost.items_added,
            added_titles=boost.added_titles,
        ),
        message="Study plan updated with priority weak topics.",
    )

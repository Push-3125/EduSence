"""Pydantic request and response schemas for progress API."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class CourseProgressResponseData(BaseModel):
    """Payload schema for an individual course progress report."""

    course_id: uuid.UUID = Field(..., description="Course UUID")
    course_name: str = Field(..., description="Course name")
    course_code: str = Field(..., description="Course code or empty string")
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


__all__ = [
    "CourseProgressResponseData",
    "DashboardProgressResponseData",
    "CourseProgressResponse",
    "CourseProgressListResponse",
    "DashboardProgressResponse",
    "WeaknessProfileData",
    "CourseWeaknessAnalysisData",
    "WeaknessListResponse",
    "StudyPlanBoostData",
    "StudyPlanBoostResponse",
]

"""Pydantic request and response schemas for courses API."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator
from pydantic_core import PydanticCustomError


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
    final_exam_prompted_at: datetime | None = None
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
    """Payload schema for generating scoped course summary (YC 4)."""

    force_refresh: bool = Field(
        default=True,
        description="Whether to force regeneration of summary even if one already exists",
    )
    summary_scope_mode: str = Field(
        default="document_outline",
        description="Scope mode: 'chapter_current', 'chapter_cluster', or 'document_outline'",
    )
    chapter_ids: list[uuid.UUID] | None = Field(
        default=None,
        description="Selected chapter UUIDs for 'chapter_cluster' or 'chapter_current'",
    )
    confirm_overwrite: bool = Field(
        default=False,
        description="Set true to confirm overwriting a manually edited summary",
    )


class CourseSummaryUpdateRequest(BaseModel):
    """Payload schema for inline editing a course summary (YC 1)."""

    overview: str | None = Field(default=None, min_length=1)
    chapters: list[dict[str, Any]] | None = None
    key_concepts: list[dict[str, Any]] | None = None


class ChapterSummarizeRequest(BaseModel):
    """Payload schema for on-demand single-chapter summarization (QĐ #8 Phương án A)."""

    confirm_overwrite: bool = Field(
        default=False,
        description="Set true to overwrite a manually edited chapter summary",
    )


class ChapterSummaryUpdateRequest(BaseModel):
    """Payload schema for inline editing a chapter summary (YC 1)."""

    title: str | None = Field(default=None, min_length=1, max_length=500)
    short_description: str | None = None
    detailed_summary: str | None = None
    key_topics: list[str] | None = None
    key_concepts: list[dict[str, Any]] | None = None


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
    summary_scope_mode: str = "document_outline"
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
    status: str = "pending"
    is_edited: bool = False
    has_summary: bool = False
    clo_ids: list[str] = Field(default_factory=list)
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
    status: str = "pending"
    is_edited: bool = False
    has_summary: bool = False
    clo_ids: list[str] = Field(default_factory=list)
    summary_scope_mode: str = "chapter_current"
    created_at: datetime
    updated_at: datetime


class CourseChapterDetailResponse(BaseModel):
    """Standardized API response envelope for a single chapter detail view."""

    success: bool = True
    data: ChapterDetailData
    message: str = "Chapter detail retrieved successfully."


__all__ = [
    "CourseCreateRequest",
    "CourseUpdateRequest",
    "CourseData",
    "CourseResponse",
    "CourseListData",
    "CourseListResponse",
    "CourseActionResponse",
    "CourseSummaryRequest",
    "CourseSummaryUpdateRequest",
    "ChapterSummarizeRequest",
    "ChapterSummaryUpdateRequest",
    "CourseSummaryData",
    "CourseSummaryResponse",
    "ChapterListItemData",
    "CourseChapterListData",
    "CourseChapterListResponse",
    "ChapterDetailData",
    "CourseChapterDetailResponse",
]

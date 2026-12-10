"""Pydantic request and response schemas for question_banks API."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic_core import PydanticCustomError


class QuestionDTO(BaseModel):
    """Data Transfer Object representing a Question entity."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    question_bank_id: uuid.UUID
    course_id: uuid.UUID | None = None
    chapter_id: uuid.UUID | None = None
    question_type: str
    content: str
    options: list[Any] | None = None
    correct_answer: str | None = None
    explanation: str | None = None
    difficulty: str = "medium"
    taxonomy_level: str | None = "comprehension"
    chapter_index: int | None = None
    chapter_name: str | None = None
    citation_metadata: dict[str, Any] | None = None
    document_name: str | None = None
    page_number: int | None = None
    quote_snippet: str | None = None
    accepted_synonyms: list[str] = Field(default_factory=list)
    clo_ids: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_orm(cls, q: Any) -> QuestionDTO:
        """Create QuestionDTO from SQLAlchemy Question model."""
        raw_meta = getattr(q, "citation_metadata", None)
        meta = raw_meta if isinstance(raw_meta, dict) else None
        return cls(
            id=q.id,
            question_bank_id=q.question_bank_id,
            course_id=getattr(q, "course_id", None),
            chapter_id=getattr(q, "chapter_id", None),
            question_type=q.question_type,
            content=q.content,
            options=q.options,
            correct_answer=q.correct_answer,
            explanation=q.explanation,
            difficulty=q.difficulty,
            taxonomy_level=getattr(q, "taxonomy_level", "comprehension") or "comprehension",
            chapter_index=getattr(q, "chapter_index", None),
            chapter_name=getattr(q, "chapter_name", None),
            citation_metadata=meta,
            document_name=meta.get("document_name") if meta else None,
            page_number=meta.get("page_number") if meta else None,
            quote_snippet=meta.get("quote_snippet") if meta else None,
            accepted_synonyms=list(getattr(q, "accepted_synonyms", None) or []),
            clo_ids=[str(c) for c in (getattr(q, "clo_ids", None) or [])],
            created_at=q.created_at,
            updated_at=q.updated_at,
        )


class PracticeQuestionDTO(BaseModel):
    """Sanitized Question DTO for student practice & retrieval (excludes correct_answer and explanation)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    question_bank_id: uuid.UUID
    course_id: uuid.UUID | None = None
    chapter_id: uuid.UUID | None = None
    question_type: str
    content: str
    options: list[Any] | None = None
    difficulty: str = "medium"
    taxonomy_level: str | None = "comprehension"
    chapter_index: int | None = None
    chapter_name: str | None = None
    citation_metadata: dict[str, Any] | None = None
    document_name: str | None = None
    page_number: int | None = None
    quote_snippet: str | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_orm(cls, q: Any) -> PracticeQuestionDTO:
        """Create PracticeQuestionDTO from SQLAlchemy Question model without answer key fields."""
        raw_meta = getattr(q, "citation_metadata", None)
        meta = raw_meta if isinstance(raw_meta, dict) else None
        return cls(
            id=q.id,
            question_bank_id=q.question_bank_id,
            course_id=getattr(q, "course_id", None),
            chapter_id=getattr(q, "chapter_id", None),
            question_type=q.question_type,
            content=q.content,
            options=q.options,
            difficulty=q.difficulty,
            taxonomy_level=getattr(q, "taxonomy_level", "comprehension") or "comprehension",
            chapter_index=getattr(q, "chapter_index", None),
            chapter_name=getattr(q, "chapter_name", None),
            citation_metadata=meta,
            document_name=meta.get("document_name") if meta else None,
            page_number=meta.get("page_number") if meta else None,
            quote_snippet=meta.get("quote_snippet") if meta else None,
            created_at=q.created_at,
            updated_at=q.updated_at,
        )

    @classmethod
    def from_question_dto(cls, q: QuestionDTO) -> PracticeQuestionDTO:
        """Create PracticeQuestionDTO from QuestionDTO by stripping answer key fields."""
        return cls(
            id=q.id,
            question_bank_id=q.question_bank_id,
            course_id=q.course_id,
            chapter_id=q.chapter_id,
            question_type=q.question_type,
            content=q.content,
            options=q.options,
            difficulty=q.difficulty,
            taxonomy_level=q.taxonomy_level,
            chapter_index=q.chapter_index,
            chapter_name=q.chapter_name,
            citation_metadata=q.citation_metadata,
            document_name=q.document_name,
            page_number=q.page_number,
            quote_snippet=q.quote_snippet,
            created_at=q.created_at,
            updated_at=q.updated_at,
        )


class QuestionBankDTO(BaseModel):
    """Data Transfer Object representing a QuestionBank entity with its questions."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    course_id: uuid.UUID | None = None
    document_id: uuid.UUID | None = None
    name: str
    description: str | None = None
    bank_type: str = "document"
    preset_type: str | None = None
    chapter_index: int | None = None
    chapter_name: str | None = None
    status: str = "ACTIVE"
    question_count: int = 0
    source_type: str | None = None
    is_fallback: bool = False
    fallback_message: str | None = None
    questions: list[QuestionDTO] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_orm(
        cls,
        bank: Any,
        *,
        is_fallback: bool = False,
        fallback_message: str | None = None,
    ) -> QuestionBankDTO:
        """Create QuestionBankDTO from SQLAlchemy QuestionBank model."""
        raw_effective = getattr(bank, "effective_questions", None)
        resolved_questions = (
            raw_effective if isinstance(raw_effective, list) else (bank.questions or [])
        )
        raw_count = getattr(bank, "question_count", None)
        resolved_count = (
            max(int(raw_count), len(resolved_questions))
            if isinstance(raw_count, int)
            else len(resolved_questions)
        )
        raw_status = getattr(bank, "status", None)
        resolved_status = raw_status if isinstance(raw_status, str) and raw_status else "ACTIVE"
        raw_source_type = getattr(bank, "source_type", None)
        resolved_source_type = raw_source_type if isinstance(raw_source_type, str) else None
        return cls(
            id=bank.id,
            user_id=bank.user_id,
            course_id=bank.course_id,
            document_id=bank.document_id,
            name=bank.name,
            description=bank.description,
            bank_type=getattr(bank, "bank_type", "document") or "document",
            preset_type=getattr(bank, "preset_type", None),
            chapter_index=getattr(bank, "chapter_index", None),
            chapter_name=getattr(bank, "chapter_name", None),
            status=resolved_status,
            question_count=resolved_count,
            source_type=resolved_source_type,
            is_fallback=is_fallback,
            fallback_message=fallback_message,
            questions=[QuestionDTO.from_orm(q) for q in resolved_questions],
            created_at=bank.created_at,
            updated_at=bank.updated_at,
        )


class PersonalQuestionBankItemDTO(BaseModel):
    """Personal question bank item DTO with answer and explanation for the question creator."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID | None = None
    course_name: str | None = None
    chapter_id: uuid.UUID | None = None
    chapter_index: int | None = None
    chapter_name: str | None = None
    question_type: str
    difficulty: str = "medium"
    content: str
    options: list[Any] | None = None
    correct_answer: str | None = None
    explanation: str | None = None
    usage_count: int = 1
    created_at: datetime


class PracticeQuestionBankDTO(BaseModel):
    """Sanitized QuestionBank DTO for practice/retrieval without leaking correct_answer."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    course_id: uuid.UUID | None = None
    document_id: uuid.UUID | None = None
    name: str
    description: str | None = None
    bank_type: str = "document"
    preset_type: str | None = None
    chapter_index: int | None = None
    chapter_name: str | None = None
    status: str = "ACTIVE"
    question_count: int = 0
    source_type: str | None = None
    is_fallback: bool = False
    fallback_message: str | None = None
    questions: list[PracticeQuestionDTO] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_bank_dto(cls, bank: QuestionBankDTO) -> PracticeQuestionBankDTO:
        """Convert QuestionBankDTO into PracticeQuestionBankDTO omitting correct_answer."""
        return cls(
            id=bank.id,
            user_id=bank.user_id,
            course_id=bank.course_id,
            document_id=bank.document_id,
            name=bank.name,
            description=bank.description,
            bank_type=bank.bank_type,
            preset_type=bank.preset_type,
            chapter_index=bank.chapter_index,
            chapter_name=bank.chapter_name,
            status=bank.status,
            question_count=bank.question_count,
            source_type=bank.source_type,
            is_fallback=bank.is_fallback,
            fallback_message=bank.fallback_message,
            questions=[PracticeQuestionDTO.from_question_dto(q) for q in bank.questions],
            created_at=bank.created_at,
            updated_at=bank.updated_at,
        )


class CourseQuestionBankDTO(BaseModel):
    """Centralized 3-tab question bank DTO for a course (without correct_answer)."""

    course_id: uuid.UUID
    items: list[PracticeQuestionDTO] = Field(default_factory=list)
    total: int = 0
    counts_by_type: dict[str, int] = Field(
        default_factory=lambda: {"multiple_choice": 0, "short_answer": 0, "essay": 0}
    )


class GenerateQuestionsRequest(BaseModel):
    """Request payload for automated question generation (legacy document mode or Mode 1 custom)."""

    document_id: uuid.UUID | None = None
    num_questions: int = Field(
        default=5, ge=1, le=20, description="Number of questions to generate (1-20) in document mode"
    )
    question_type: str = Field(
        default="multiple_choice",
        description="Type of questions ('multiple_choice', 'short_answer', 'essay', or 'mixed')",
    )
    difficulty: str = Field(
        default="medium",
        description="Difficulty level ('easy', 'medium', or 'hard')",
    )
    # Mode 1 Custom 4-step fields (used when course_id is provided)
    course_id: uuid.UUID | None = Field(
        default=None, description="Target course UUID for Mode 1 custom generation"
    )
    document_ids: list[uuid.UUID] | None = Field(
        default=None, description="Optional embedded document UUIDs (defaults to all in course)"
    )
    chapter_ids: list[uuid.UUID] | None = Field(
        default=None, description="Optional chapter UUIDs to scope generation"
    )
    num_multiple_choice: int = Field(
        default=0, ge=0, le=50, description="Number of multiple-choice questions (0-50)"
    )
    num_short_answer: int = Field(
        default=0, ge=0, le=20, description="Number of short-answer questions (0-20)"
    )
    num_essay: int = Field(
        default=0, ge=0, le=10, description="Number of essay questions (0-10)"
    )
    quiz_set_id: uuid.UUID | None = Field(
        default=None, description="Optional existing question bank / quiz set UUID for in-place regeneration"
    )
    bank_id: uuid.UUID | None = Field(
        default=None, description="Alias for quiz_set_id for in-place regeneration"
    )

    @model_validator(mode="after")
    def validate_mode_payload(self) -> Self:
        if self.course_id is not None:
            total = self.num_multiple_choice + self.num_short_answer + self.num_essay
            if total < 1:
                raise PydanticCustomError(
                    "value_error",
                    "Total requested questions (num_multiple_choice + num_short_answer + num_essay) must be at "
                    "least 1.",
                )
            if total > 30:
                raise PydanticCustomError(
                    "value_error",
                    "Total requested questions per request cannot exceed 30.",
                )
        elif self.document_id is None:
            raise PydanticCustomError(
                "value_error",
                "Either 'document_id' or 'course_id' must be provided.",
            )
        return self


class GenerateCustomQuestionsRequest(BaseModel):
    """Request payload for Mode 1 (Custom 4-step) course question generation."""

    course_id: uuid.UUID = Field(..., description="Step 1: Target course UUID")
    document_ids: list[uuid.UUID] | None = Field(
        default=None,
        description="Step 2: Optional document UUIDs (if None/empty, uses all embedded docs in course)",
    )
    chapter_ids: list[uuid.UUID] | None = Field(
        default=None,
        description="Step 3: Optional chapter UUIDs scoped to selected documents",
    )
    num_multiple_choice: int = Field(
        default=0, ge=0, le=30, description="Step 4: Multiple-choice count (0-30)"
    )
    num_short_answer: int = Field(
        default=0, ge=0, le=20, description="Step 4: Short-answer count (0-20)"
    )
    num_essay: int = Field(
        default=0, ge=0, le=10, description="Step 4: Essay count (0-10)"
    )
    difficulty: Literal["easy", "medium", "hard"] = Field(
        default="medium",
        description="Step 4: Difficulty level ('easy', 'medium', or 'hard')",
    )
    mode: str | None = Field(
        default=None,
        description="Optional generation mode (e.g. 'weakness_70_30' for 70% weak / 30% reinforcement)",
    )
    preset_type: Literal["chapter_review"] | None = Field(
        default=None,
        description="Optional preset tag ('chapter_review' when created from ChapterDetailPage Entry Point 1)",
    )
    weak_chapter_ids: list[uuid.UUID] | None = Field(
        default=None,
        description="Optional weak chapter UUIDs emphasized in 'weakness_70_30' mode",
    )
    quiz_set_id: uuid.UUID | None = Field(
        default=None, description="Optional existing question bank / quiz set UUID for in-place regeneration"
    )
    bank_id: uuid.UUID | None = Field(
        default=None, description="Alias for quiz_set_id for in-place regeneration"
    )

    @model_validator(mode="after")
    def validate_total_questions(self) -> Self:
        total = self.num_multiple_choice + self.num_short_answer + self.num_essay
        if total < 1:
            raise PydanticCustomError(
                "value_error",
                "Total requested questions (num_multiple_choice + num_short_answer + num_essay) must be at least 1.",
            )
        if total > 30:
            raise PydanticCustomError(
                "value_error",
                "Total requested questions per request cannot exceed 30.",
            )
        return self


class GenerateCourseCustomQuestionsRequest(BaseModel):
    """Request payload for Mode 1 (Custom 4-step) course question generation with path course_id."""

    course_id: uuid.UUID | None = Field(
        default=None, description="Optional course UUID (defaults to path course_id)"
    )
    document_ids: list[uuid.UUID] | None = Field(
        default=None,
        description="Step 2: Optional document UUIDs (if None/empty, uses all embedded docs in course)",
    )
    chapter_ids: list[uuid.UUID] | None = Field(
        default=None,
        description="Step 3: Optional chapter UUIDs scoped to selected documents",
    )
    num_multiple_choice: int = Field(
        default=0, ge=0, le=30, description="Step 4: Multiple-choice count (0-30)"
    )
    num_short_answer: int = Field(
        default=0, ge=0, le=20, description="Step 4: Short-answer count (0-20)"
    )
    num_essay: int = Field(
        default=0, ge=0, le=10, description="Step 4: Essay count (0-10)"
    )
    difficulty: Literal["easy", "medium", "hard"] = Field(
        default="medium",
        description="Step 4: Difficulty level ('easy', 'medium', or 'hard')",
    )
    mode: str | None = Field(
        default=None,
        description="Optional generation mode (e.g. 'weakness_70_30' for 70% weak / 30% reinforcement)",
    )
    preset_type: Literal["chapter_review"] | None = Field(
        default=None,
        description="Optional preset tag ('chapter_review' when created from ChapterDetailPage Entry Point 1)",
    )
    weak_chapter_ids: list[uuid.UUID] | None = Field(
        default=None,
        description="Optional weak chapter UUIDs emphasized in 'weakness_70_30' mode",
    )
    quiz_set_id: uuid.UUID | None = Field(
        default=None, description="Optional existing question bank / quiz set UUID for in-place regeneration"
    )
    bank_id: uuid.UUID | None = Field(
        default=None, description="Alias for quiz_set_id for in-place regeneration"
    )

    @model_validator(mode="after")
    def validate_total_questions(self) -> Self:
        total = self.num_multiple_choice + self.num_short_answer + self.num_essay
        if total < 1:
            raise PydanticCustomError(
                "value_error",
                "Total requested questions (num_multiple_choice + num_short_answer + num_essay) must be at least 1.",
            )
        if total > 30:
            raise PydanticCustomError(
                "value_error",
                "Total requested questions per request cannot exceed 30.",
            )
        return self


class GenerateCourseQuestionsRequest(BaseModel):
    """Request payload for Mode 2 generating question bank for a course using approved presets."""

    preset: str = Field(
        default="midterm",
        pattern="^(chapter_review|midterm|final)$",
        description="Exam preset: 'chapter_review', 'midterm', or 'final'",
    )
    chapter_id: uuid.UUID | None = Field(
        default=None, description="Optional chapter UUID (for chapter_review)"
    )
    chapter_index: int | None = Field(
        default=None, ge=1, description="Optional chapter index (for chapter_review)"
    )
    chapter_name: str | None = Field(
        default=None, description="Optional chapter title (for chapter_review)"
    )
    quiz_set_id: uuid.UUID | None = Field(
        default=None, description="Optional existing question bank / quiz set UUID for in-place regeneration"
    )
    bank_id: uuid.UUID | None = Field(
        default=None, description="Alias for quiz_set_id for in-place regeneration"
    )


class CreateQuestionBankRequest(BaseModel):
    """Request payload for manually creating an empty question bank."""

    name: str = Field(..., min_length=1, max_length=255, description="Bank title")
    description: str | None = Field(default=None, description="Optional description")
    course_id: uuid.UUID | None = Field(default=None, description="Optional linked course UUID")
    document_id: uuid.UUID | None = Field(default=None, description="Optional linked document UUID")


class CreateQuestionRequest(BaseModel):
    """Request payload for manually adding a question to a bank."""

    question_type: str = Field(
        ..., description="Question type ('multiple_choice', 'short_answer', or 'essay')"
    )
    content: str = Field(..., min_length=1, description="Question text prompt")
    options: list[str] | None = Field(
        default=None, description="Array of choices (required for multiple_choice)"
    )
    correct_answer: str | None = Field(default=None, description="Correct answer text")
    explanation: str | None = Field(default=None, description="Pedagogical explanation")
    difficulty: str = Field(
        default="medium", description="Difficulty ('easy', 'medium', or 'hard')"
    )
    chapter_id: uuid.UUID | None = Field(default=None, description="Optional linked chapter UUID")
    chapter_index: int | None = Field(default=None, ge=1, description="Optional chapter index")
    chapter_name: str | None = Field(default=None, description="Optional chapter title")
    taxonomy_level: str | None = Field(
        default="comprehension", description="Optional Bloom taxonomy level"
    )


class QuestionBankResponse(BaseModel):
    """Standardized single question bank response envelope (excludes correct_answer)."""

    success: bool = True
    data: PracticeQuestionBankDTO
    is_fallback: bool = False
    fallback_message: str | None = None
    message: str = "Question bank retrieved successfully."


class QuestionBankListResponse(BaseModel):
    """Standardized question bank list response envelope (excludes correct_answer)."""

    success: bool = True
    data: list[PracticeQuestionBankDTO]
    message: str = "Question banks retrieved successfully."
    meta: dict[str, Any] | None = None


class QuestionResponse(BaseModel):
    """Standardized single question response envelope (excludes correct_answer)."""

    success: bool = True
    data: PracticeQuestionDTO
    message: str = "Question retrieved successfully."


class CourseQuestionBankData(BaseModel):
    """Centralized 3-tab course question bank payload (excludes correct_answer)."""

    course_id: uuid.UUID
    items: list[PracticeQuestionDTO]
    total: int
    counts_by_type: dict[str, int]


class CourseQuestionBankResponse(BaseModel):
    """Standardized centralized course question bank response envelope."""

    success: bool = True
    data: CourseQuestionBankData
    message: str = "Course question bank retrieved successfully."
    meta: dict[str, Any] | None = None


class DeleteResponse(BaseModel):
    """Standardized deletion response envelope."""

    success: bool = True
    data: Any | None = None
    message: str = "Resource deleted successfully."


class PracticeGenerateCounts(BaseModel):
    """Question counts per type for POST /api/v1/practice/generate."""

    multiple_choice: int = Field(default=0, ge=0, le=50)
    short_answer: int = Field(default=0, ge=0, le=20)
    essay: int = Field(default=0, ge=0, le=10)


class PracticeGenerateRequest(BaseModel):
    """Request payload for POST /api/v1/practice/generate (Global Pool + Delta)."""

    course_id: uuid.UUID
    chapter_ids: list[uuid.UUID] | None = None
    counts: PracticeGenerateCounts
    difficulty: Literal["easy", "medium", "hard"] = "medium"

    @model_validator(mode="after")
    def validate_total(self) -> Self:
        total = self.counts.multiple_choice + self.counts.short_answer + self.counts.essay
        if total < 1:
            raise PydanticCustomError(
                "value_error",
                "Total requested questions must be at least 1.",
            )
        if total > 30:
            raise PydanticCustomError(
                "value_error",
                "Total requested questions per request cannot exceed 30.",
            )
        return self


class PersonalQuestionBankListData(BaseModel):
    """Data payload for GET /api/v1/question-bank."""

    items: list[PersonalQuestionBankItemDTO]
    total: int
    page: int
    limit: int
    counts_by_type: dict[str, int] = Field(
        default_factory=lambda: {
            "all": 0,
            "multiple_choice": 0,
            "short_answer": 0,
            "essay": 0,
        }
    )


class PersonalQuestionBankResponse(BaseModel):
    """Standardized response envelope for GET /api/v1/question-bank."""

    success: bool = True
    data: PersonalQuestionBankListData
    message: str = "Personal question bank retrieved successfully."


class CreateQuizFromBankRequest(BaseModel):
    """Request payload for POST /api/v1/question-bank/create-quiz."""

    question_ids: list[uuid.UUID] = Field(..., min_length=1)
    title: str | None = Field(default=None, max_length=255)


class CreateQuizFromBankData(BaseModel):
    """Response payload containing created QuestionBank and started PracticeAttempt ID."""

    bank: PracticeQuestionBankDTO
    attempt_id: uuid.UUID


class CreateQuizFromBankResponse(BaseModel):
    """Standardized response envelope for POST /api/v1/question-bank/create-quiz."""

    success: bool = True
    data: CreateQuizFromBankData
    message: str = "Practice quiz created successfully from selected questions."


class QuestionBankJobData(BaseModel):
    """Payload returned with HTTP 202 Accepted when question generation is queued asynchronously."""

    job_id: uuid.UUID
    status: str = "queued"
    progress: int = 0


class QuestionBankJobResponse(BaseModel):
    """Envelope response for asynchronous question bank generation jobs."""

    success: bool = True
    data: QuestionBankJobData
    message: str = "Question bank generation job queued."


__all__ = [
    "GenerateQuestionsRequest",
    "GenerateCustomQuestionsRequest",
    "GenerateCourseCustomQuestionsRequest",
    "GenerateCourseQuestionsRequest",
    "CreateQuestionBankRequest",
    "CreateQuestionRequest",
    "QuestionBankResponse",
    "QuestionBankListResponse",
    "QuestionResponse",
    "CourseQuestionBankData",
    "CourseQuestionBankResponse",
    "DeleteResponse",
    "PracticeGenerateCounts",
    "PracticeGenerateRequest",
    "PersonalQuestionBankListData",
    "PersonalQuestionBankResponse",
    "CreateQuizFromBankRequest",
    "CreateQuizFromBankData",
    "CreateQuizFromBankResponse",
]

"""Question Banks API router for practice questions and automated question generation (US 2.15 / US 2.16).

Adheres strictly to:
- Invariant 2: Router stays thin; delegates all logic to QuestionGenerationService. Never imports repositories.
- Invariant 6: Strict tenant isolation (scoped to authenticated user_id).
- Invariant 7: Handles QuotaExceededError (429) and QuotaServiceUnavailableError (503 fail-closed).
- Standard Envelope: { success: true, data: ..., message: ... } for all successful responses.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal, NoReturn, Self

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field, model_validator
from pydantic_core import PydanticCustomError

from app.core.security import get_current_active_user
from app.providers.gemini_adapter import (
    GeminiAdapterError,
    GeminiCircuitOpenError,
    GeminiRateLimitError,
    GeminiServiceUnavailableError,
    GeminiTimeoutError,
)
from app.services.auth_service import UserDTO
from app.services.export_service import (
    ExportForbiddenError,
    ExportNotFoundError,
    ExportService,
    ExportValidationError,
    get_export_service,
)
from app.services.practice_service import PracticeService, get_practice_service
from app.services.question_generation_service import (
    CourseNotFoundError,
    CourseQuestionBankDTO,
    DocumentNotFoundError,
    EmptyDocumentError,
    InvalidQuestionConfigError,
    PersonalQuestionBankItemDTO,
    PracticeQuestionBankDTO,
    PracticeQuestionDTO,
    QuestionBankDTO,
    QuestionBankFallbackEmptyError,
    QuestionBankNotFoundError,
    QuestionGenerationService,
    QuestionNotFoundError,
    QuotaExceededError,
    QuotaServiceUnavailableError,
    get_question_service,
)

router = APIRouter(prefix="/api/v1", tags=["question-banks"])


# ---------------------------------------------------------------------------
# Request & Response Schemas
# ---------------------------------------------------------------------------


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
                    "Total requested questions (num_multiple_choice + num_short_answer + num_essay) must be at least 1.",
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


# ---------------------------------------------------------------------------
# Shared Helpers
# ---------------------------------------------------------------------------


def _build_bank_response(bank: QuestionBankDTO, default_message: str) -> QuestionBankResponse:
    """Build standardized QuestionBankResponse stripping answer keys via PracticeQuestionBankDTO."""
    practice_bank = PracticeQuestionBankDTO.from_bank_dto(bank)
    return QuestionBankResponse(
        success=True,
        data=practice_bank,
        is_fallback=bank.is_fallback,
        fallback_message=bank.fallback_message,
        message=bank.fallback_message if bank.is_fallback and bank.fallback_message else default_message,
    )


def _raise_generation_http_error(exc: Exception) -> NoReturn:
    """Translate domain and AI adapter errors from question generation into HTTP exceptions."""
    if isinstance(exc, (DocumentNotFoundError, CourseNotFoundError)):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    if isinstance(exc, EmptyDocumentError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if isinstance(exc, InvalidQuestionConfigError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    if isinstance(exc, QuotaExceededError):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Daily AI question generation quota limit reached.",
        ) from exc
    if isinstance(exc, QuotaServiceUnavailableError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Quota service temporarily unavailable (fail-closed).",
        ) from exc
    if isinstance(exc, QuestionBankFallbackEmptyError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    if isinstance(exc, GeminiRateLimitError):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Google Gemini rate limit reached. Please try again shortly.",
        ) from exc
    if isinstance(exc, GeminiCircuitOpenError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI service circuit breaker open due to high upstream failure rate.",
        ) from exc
    if isinstance(exc, GeminiTimeoutError):
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="AI service timed out while generating questions.",
        ) from exc
    if isinstance(exc, (GeminiServiceUnavailableError, GeminiAdapterError)):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI service temporarily unavailable. Please try again shortly.",
        ) from exc
    raise exc


def _to_course_question_bank_response(
    dto: CourseQuestionBankDTO,
    skip: int,
    limit: int,
) -> CourseQuestionBankResponse:
    """Convert CourseQuestionBankDTO into standardized CourseQuestionBankResponse."""
    return CourseQuestionBankResponse(
        success=True,
        data=CourseQuestionBankData(
            course_id=dto.course_id,
            items=dto.items,
            total=dto.total,
            counts_by_type=dto.counts_by_type,
        ),
        message="Course question bank retrieved successfully.",
        meta={"total": dto.total, "skip": skip, "limit": limit},
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/question-banks/generate",
    response_model=QuestionBankResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate question bank from document or custom course configuration using AI",
)
async def generate_question_bank(
    body: GenerateQuestionsRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    question_service: Annotated[QuestionGenerationService, Depends(get_question_service)],
) -> QuestionBankResponse:
    """Generate multiple-choice, short-answer, essay, or mixed questions from document or Mode 1 custom config."""
    try:
        if body.course_id is not None:
            bank = await question_service.generate_custom_question_bank(
                user_id=current_user.id,
                course_id=body.course_id,
                document_ids=body.document_ids,
                chapter_ids=body.chapter_ids,
                num_multiple_choice=body.num_multiple_choice,
                num_short_answer=body.num_short_answer,
                num_essay=body.num_essay,
                difficulty=body.difficulty,
                plan_code=current_user.current_plan_code or "free",
                quiz_set_id=body.quiz_set_id or body.bank_id,
            )
        else:
            assert body.document_id is not None
            bank = await question_service.generate_questions_from_document(
                user_id=current_user.id,
                document_id=body.document_id,
                num_questions=body.num_questions,
                question_type=body.question_type,
                difficulty=body.difficulty,
                plan_code=current_user.current_plan_code or "free",
                quiz_set_id=body.quiz_set_id or body.bank_id,
            )
        return _build_bank_response(bank, "Question bank generated successfully.")
    except Exception as exc:
        _raise_generation_http_error(exc)


@router.post(
    "/question-banks/generate-custom",
    response_model=QuestionBankResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Mode 1: Generate custom 4-step question bank for a course",
)
async def generate_custom_question_bank(
    body: GenerateCustomQuestionsRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    question_service: Annotated[QuestionGenerationService, Depends(get_question_service)],
) -> QuestionBankResponse:
    """Generate a custom question bank following the 4-step course/document/chapter/counts flow."""
    try:
        bank = await question_service.generate_custom_question_bank(
            user_id=current_user.id,
            course_id=body.course_id,
            document_ids=body.document_ids,
            chapter_ids=body.chapter_ids,
            num_multiple_choice=body.num_multiple_choice,
            num_short_answer=body.num_short_answer,
            num_essay=body.num_essay,
            difficulty=body.difficulty,
            plan_code=current_user.current_plan_code or "free",
            quiz_set_id=body.quiz_set_id or body.bank_id,
            mode=body.mode,
            preset_type=body.preset_type,
            weak_chapter_ids=body.weak_chapter_ids,
        )
        return _build_bank_response(bank, "Custom question bank generated successfully.")
    except Exception as exc:
        _raise_generation_http_error(exc)


@router.post(
    "/courses/{course_id}/question-banks/generate-custom",
    response_model=QuestionBankResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Mode 1: Generate custom 4-step question bank for a course (course-scoped path)",
)
async def generate_course_custom_question_bank(
    course_id: uuid.UUID,
    body: GenerateCourseCustomQuestionsRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    question_service: Annotated[QuestionGenerationService, Depends(get_question_service)],
) -> QuestionBankResponse:
    """Generate a custom question bank for a course following the 4-step flow."""
    try:
        bank = await question_service.generate_custom_question_bank(
            user_id=current_user.id,
            course_id=course_id,
            document_ids=body.document_ids,
            chapter_ids=body.chapter_ids,
            num_multiple_choice=body.num_multiple_choice,
            num_short_answer=body.num_short_answer,
            num_essay=body.num_essay,
            difficulty=body.difficulty,
            plan_code=current_user.current_plan_code or "free",
            quiz_set_id=body.quiz_set_id or body.bank_id,
            mode=body.mode,
            preset_type=body.preset_type,
            weak_chapter_ids=body.weak_chapter_ids,
        )
        return _build_bank_response(bank, "Custom question bank generated successfully.")
    except Exception as exc:
        _raise_generation_http_error(exc)


@router.post(
    "/courses/{course_id}/question-banks/generate",
    response_model=QuestionBankResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate question bank for a course based on approved preset matrix",
)
async def generate_course_question_bank(
    course_id: uuid.UUID,
    body: GenerateCourseQuestionsRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    question_service: Annotated[QuestionGenerationService, Depends(get_question_service)],
) -> QuestionBankResponse:
    """Generate university-grade exam/exercise question bank for a course based on matrix presets."""
    try:
        bank = await question_service.generate_questions_for_course(
            user_id=current_user.id,
            course_id=course_id,
            preset=body.preset,
            chapter_id=body.chapter_id,
            chapter_index=body.chapter_index,
            chapter_name=body.chapter_name,
            plan_code=current_user.current_plan_code or "free",
            quiz_set_id=body.quiz_set_id or body.bank_id,
        )
        return _build_bank_response(
            bank, f"Question bank generated successfully using preset '{body.preset}'."
        )
    except Exception as exc:
        _raise_generation_http_error(exc)


@router.post(
    "/question-banks",
    response_model=QuestionBankResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an empty question bank manually",
)
async def create_question_bank(
    body: CreateQuestionBankRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    question_service: Annotated[QuestionGenerationService, Depends(get_question_service)],
) -> QuestionBankResponse:
    """Create an empty question bank for organizing practice questions."""
    try:
        bank = await question_service.create_bank(
            user_id=current_user.id,
            name=body.name,
            description=body.description,
            course_id=body.course_id,
            document_id=body.document_id,
        )
        return _build_bank_response(bank, "Question bank created successfully.")
    except (DocumentNotFoundError, CourseNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidQuestionConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc


@router.get(
    "/question-banks",
    response_model=QuestionBankListResponse,
    summary="List student's question banks",
)
async def list_question_banks(
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    question_service: Annotated[QuestionGenerationService, Depends(get_question_service)],
    skip: Annotated[int, Query(ge=0, description="Offset items")] = 0,
    limit: Annotated[int, Query(ge=1, le=100, description="Limit items per page")] = 50,
    course_id: Annotated[uuid.UUID | None, Query(description="Optional course filter")] = None,
) -> QuestionBankListResponse:
    """Retrieve all question banks owned by the authenticated student."""
    banks, total = await question_service.list_banks(
        user_id=current_user.id,
        skip=skip,
        limit=limit,
        course_id=course_id,
    )
    return QuestionBankListResponse(
        success=True,
        data=[PracticeQuestionBankDTO.from_bank_dto(b) for b in banks],
        message="Question banks retrieved successfully.",
        meta={"total": total, "skip": skip, "limit": limit},
    )


@router.get(
    "/courses/{course_id}/question-bank",
    response_model=CourseQuestionBankResponse,
    summary="Get centralized 3-tab question bank for a course (0 AI tokens)",
)
@router.get(
    "/question-banks/course/{course_id}",
    response_model=CourseQuestionBankResponse,
    summary="Get centralized 3-tab question bank for a course (0 AI tokens)",
)
async def get_course_question_bank(
    course_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    question_service: Annotated[QuestionGenerationService, Depends(get_question_service)],
    question_type: Annotated[
        Literal["multiple_choice", "short_answer", "essay"] | None,
        Query(description="Filter by question type tab"),
    ] = None,
    chapter_id: Annotated[uuid.UUID | None, Query(description="Filter by chapter UUID")] = None,
    difficulty: Annotated[
        Literal["easy", "medium", "hard"] | None,
        Query(description="Filter by difficulty level"),
    ] = None,
    skip: Annotated[int, Query(ge=0, description="Offset items")] = 0,
    limit: Annotated[int, Query(ge=1, le=100, description="Limit items per page")] = 50,
) -> CourseQuestionBankResponse:
    """Retrieve centralized 3-tab question bank for a course with counts_by_type."""
    try:
        dto = await question_service.get_course_question_bank(
            user_id=current_user.id,
            course_id=course_id,
            question_type=question_type,
            chapter_id=chapter_id,
            difficulty=difficulty,
            skip=skip,
            limit=limit,
        )
        return _to_course_question_bank_response(dto, skip=skip, limit=limit)
    except CourseNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidQuestionConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc


@router.get(
    "/question-banks/{bank_id}",
    response_model=QuestionBankResponse,
    summary="Get question bank details with questions",
)
async def get_question_bank(
    bank_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    question_service: Annotated[QuestionGenerationService, Depends(get_question_service)],
) -> QuestionBankResponse:
    """Retrieve a single question bank by ID with all its questions."""
    try:
        bank = await question_service.get_bank(
            user_id=current_user.id,
            bank_id=bank_id,
        )
        return QuestionBankResponse(
            success=True,
            data=PracticeQuestionBankDTO.from_bank_dto(bank),
            message="Question bank retrieved successfully.",
        )
    except QuestionBankNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.delete(
    "/question-banks/{bank_id}",
    response_model=DeleteResponse,
    summary="Delete a question bank and its questions",
)
async def delete_question_bank(
    bank_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    question_service: Annotated[QuestionGenerationService, Depends(get_question_service)],
) -> DeleteResponse:
    """Delete a question bank and cascade all associated questions."""
    try:
        await question_service.delete_bank(
            user_id=current_user.id,
            bank_id=bank_id,
        )
        return DeleteResponse(
            success=True,
            data=None,
            message="Question bank deleted successfully.",
        )
    except QuestionBankNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/question-banks/{bank_id}/questions",
    response_model=QuestionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a question manually to a question bank",
)
async def add_question_to_bank(
    bank_id: uuid.UUID,
    body: CreateQuestionRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    question_service: Annotated[QuestionGenerationService, Depends(get_question_service)],
) -> QuestionResponse:
    """Manually add a multiple-choice or essay question to an existing bank."""
    try:
        question = await question_service.add_question(
            user_id=current_user.id,
            bank_id=bank_id,
            question_type=body.question_type,
            content=body.content,
            options=body.options,
            correct_answer=body.correct_answer,
            explanation=body.explanation,
            difficulty=body.difficulty,
            chapter_id=body.chapter_id,
            chapter_index=body.chapter_index,
            chapter_name=body.chapter_name,
            taxonomy_level=body.taxonomy_level,
        )
        return QuestionResponse(
            success=True,
            data=PracticeQuestionDTO.from_question_dto(question),
            message="Question added successfully.",
        )
    except QuestionBankNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidQuestionConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc


@router.delete(
    "/question-banks/{bank_id}/questions/{question_id}",
    response_model=DeleteResponse,
    summary="Delete a question from a question bank",
)
async def delete_question_from_bank(
    bank_id: uuid.UUID,
    question_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    question_service: Annotated[QuestionGenerationService, Depends(get_question_service)],
) -> DeleteResponse:
    """Delete a question from a bank, verifying ownership."""
    try:
        await question_service.delete_question(
            user_id=current_user.id,
            bank_id=bank_id,
            question_id=question_id,
        )
        return DeleteResponse(
            success=True,
            data=None,
            message="Question deleted successfully.",
        )
    except QuestionBankNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except QuestionNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Shared Pool Generation & Personal Question Bank Endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/practice/generate",
    response_model=QuestionBankResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate practice quiz using shared Global Pool + Delta AI generation",
)
async def practice_generate_quiz(
    body: PracticeGenerateRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    question_service: Annotated[QuestionGenerationService, Depends(get_question_service)],
) -> QuestionBankResponse:
    """Generate a practice quiz prioritizing existing Global Pool questions and AI delta fill."""
    try:
        bank = await question_service.generate_custom_question_bank(
            user_id=current_user.id,
            course_id=body.course_id,
            document_ids=None,
            chapter_ids=body.chapter_ids,
            num_multiple_choice=body.counts.multiple_choice,
            num_short_answer=body.counts.short_answer,
            num_essay=body.counts.essay,
            difficulty=body.difficulty,
            plan_code=current_user.current_plan_code or "free",
        )
        return _build_bank_response(bank, "Practice quiz generated successfully.")
    except Exception as exc:
        _raise_generation_http_error(exc)


@router.get(
    "/question-bank",
    response_model=PersonalQuestionBankResponse,
    summary="List authenticated user's personal question bank (created_by == current_user AND visible)",
)
async def list_personal_question_bank(
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    question_service: Annotated[QuestionGenerationService, Depends(get_question_service)],
    course_id: Annotated[uuid.UUID | None, Query(description="Filter by course UUID")] = None,
    chapter_id: Annotated[uuid.UUID | None, Query(description="Filter by chapter UUID")] = None,
    question_type: Annotated[
        Literal["multiple_choice", "short_answer", "essay"] | None,
        Query(description="Filter by question type"),
    ] = None,
    difficulty: Annotated[
        Literal["easy", "medium", "hard"] | None,
        Query(description="Filter by difficulty level"),
    ] = None,
    q: Annotated[str | None, Query(description="Search question content")] = None,
    page: Annotated[int, Query(ge=1, description="1-based page number")] = 1,
    limit: Annotated[int, Query(ge=1, le=100, description="Items per page")] = 20,
) -> PersonalQuestionBankResponse:
    """List questions created by current_user with is_visible_to_creator = TRUE."""
    items, total, counts_by_type = await question_service.list_personal_question_bank(
        user_id=current_user.id,
        course_id=course_id,
        chapter_id=chapter_id,
        question_type=question_type,
        difficulty=difficulty,
        q=q,
        page=page,
        limit=limit,
    )
    return PersonalQuestionBankResponse(
        success=True,
        data=PersonalQuestionBankListData(
            items=items,
            total=total,
            page=page,
            limit=limit,
            counts_by_type=counts_by_type,
        ),
        message="Personal question bank retrieved successfully.",
    )


@router.delete(
    "/question-bank/{question_id}",
    response_model=DeleteResponse,
    summary="Soft-hide a question from the creator's personal question bank",
)
async def soft_hide_personal_question(
    question_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    question_service: Annotated[QuestionGenerationService, Depends(get_question_service)],
) -> DeleteResponse:
    """Set is_visible_to_creator = FALSE without deleting the record from the shared pool."""
    try:
        await question_service.soft_hide_personal_question(
            user_id=current_user.id,
            question_id=question_id,
        )
        return DeleteResponse(
            success=True,
            data=None,
            message="Question removed from your personal question bank.",
        )
    except QuestionNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/question-bank/create-quiz",
    response_model=CreateQuizFromBankResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a practice quiz and start an attempt from selected personal bank questions (0 AI tokens)",
)
async def create_quiz_from_personal_bank(
    body: CreateQuizFromBankRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    question_service: Annotated[QuestionGenerationService, Depends(get_question_service)],
    practice_service: Annotated[PracticeService, Depends(get_practice_service)],
) -> CreateQuizFromBankResponse:
    """Create a QuestionBank from selected personal question IDs and start a PracticeAttempt."""
    try:
        bank_dto = await question_service.create_quiz_from_personal_bank(
            user_id=current_user.id,
            question_ids=body.question_ids,
            title=body.title,
        )
        attempt = await practice_service.start_attempt(
            user_id=current_user.id,
            bank_id=bank_dto.id,
        )
        return CreateQuizFromBankResponse(
            success=True,
            data=CreateQuizFromBankData(
                bank=PracticeQuestionBankDTO.from_bank_dto(bank_dto),
                attempt_id=attempt.attempt_id,
            ),
            message="Practice quiz created successfully from selected questions.",
        )
    except InvalidQuestionConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    except QuestionBankNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/question-banks/{bank_id}/export",
    summary="Export a question bank as PDF or DOCX (YC 10)",
    description=(
        "Export a student's question bank in PDF or DOCX format with full Vietnamese Unicode, "
        "math formulas, Markdown tables, and CLO badges. Mode 'with_answers' requires at least "
        "one completed graded attempt on the bank."
    ),
)
async def export_question_bank(
    bank_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    export_service: Annotated[ExportService, Depends(get_export_service)],
    format: Annotated[
        Literal["pdf", "docx"],
        Query(description="Output file format ('pdf' or 'docx')"),
    ] = "pdf",
    mode: Annotated[
        Literal["questions_only", "with_answers"],
        Query(description="Export mode ('questions_only' or 'with_answers')"),
    ] = "questions_only",
) -> Response:
    """Render and download a question bank in PDF or DOCX format."""
    try:
        payload = await export_service.export_question_bank(
            user_id=current_user.id,
            bank_id=bank_id,
            fmt=format,
            mode=mode,
        )
        return Response(
            content=payload.content,
            media_type=payload.media_type,
            headers={"Content-Disposition": payload.content_disposition},
        )
    except ExportNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ExportForbiddenError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ExportValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

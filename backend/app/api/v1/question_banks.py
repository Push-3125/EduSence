"""Question Banks API router for practice questions and automated question generation (US 2.15 / US 2.16).

Adheres strictly to:
- Invariant 2: Router stays thin; delegates all logic to QuestionGenerationService. Never imports repositories.
- Invariant 6: Strict tenant isolation (scoped to authenticated user_id).
- Invariant 7: Handles QuotaExceededError (429) and QuotaServiceUnavailableError (503 fail-closed).
- Standard Envelope: { success: true, data: ..., message: ... } for all successful responses.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Literal, NoReturn

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.core.errors import (
    GeminiAdapterError,
    GeminiCircuitOpenError,
    GeminiRateLimitError,
    GeminiServiceUnavailableError,
    GeminiTimeoutError,
)
from app.core.security import get_current_active_user
from app.schemas.question_banks import (
    CourseQuestionBankData,
    CourseQuestionBankResponse,
    CreateQuestionBankRequest,
    CreateQuestionRequest,
    CreateQuizFromBankData,
    CreateQuizFromBankRequest,
    CreateQuizFromBankResponse,
    DeleteResponse,
    GenerateCourseCustomQuestionsRequest,
    GenerateCourseQuestionsRequest,
    GenerateCustomQuestionsRequest,
    GenerateQuestionsRequest,
    PersonalQuestionBankListData,
    PersonalQuestionBankResponse,
    PracticeGenerateRequest,
    QuestionBankJobData,
    QuestionBankJobResponse,
    QuestionBankListResponse,
    QuestionBankResponse,
    QuestionResponse,
)
from app.schemas.question_banks import (
    PracticeGenerateCounts as PracticeGenerateCounts,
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
    response_model=QuestionBankResponse | QuestionBankJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Generate question bank (async HTTP 202 + job_id by default, or sync via async_mode=false)",
)
async def generate_question_bank(
    body: GenerateQuestionsRequest,
    response: Response,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    question_service: Annotated[QuestionGenerationService, Depends(get_question_service)],
    async_mode: bool = Query(
        True,
        description="Queue generation in Celery worker and return HTTP 202 + job_id",
    ),
) -> QuestionBankResponse | QuestionBankJobResponse:
    """Generate multiple-choice, short-answer, essay, or mixed questions (async 202 + job_id)."""
    try:
        if async_mode and hasattr(question_service, "enqueue_async_generation_job"):
            job_payload = {
                "mode": "custom" if body.course_id is not None else "document",
                "course_id": str(body.course_id) if body.course_id else None,
                "document_id": str(body.document_id) if body.document_id else None,
                "document_ids": [str(d) for d in body.document_ids] if body.document_ids else None,
                "chapter_ids": [str(c) for c in body.chapter_ids] if body.chapter_ids else None,
                "num_questions": body.num_questions,
                "question_type": body.question_type,
                "num_multiple_choice": body.num_multiple_choice,
                "num_short_answer": body.num_short_answer,
                "num_essay": body.num_essay,
                "difficulty": body.difficulty,
                "plan_code": current_user.current_plan_code or "free",
                "quiz_set_id": (
                    str(body.quiz_set_id or body.bank_id)
                    if (body.quiz_set_id or body.bank_id)
                    else None
                ),
            }
            job_info = await question_service.enqueue_async_generation_job(
                user_id=current_user.id,
                payload=job_payload,
            )
            response.status_code = status.HTTP_202_ACCEPTED
            return QuestionBankJobResponse(
                success=True,
                data=QuestionBankJobData(**job_info),
                message="Question bank generation job queued.",
            )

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
        response.status_code = status.HTTP_201_CREATED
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
    "/courses/{course_id}/question-banks",
    response_model=CourseQuestionBankResponse,
    summary="Get centralized 3-tab question bank for a course (0 AI tokens)",
)
@router.get(
    "/courses/{course_id}/question-bank",
    response_model=CourseQuestionBankResponse,
    deprecated=True,
    include_in_schema=False,
)
@router.get(
    "/question-banks/course/{course_id}",
    response_model=CourseQuestionBankResponse,
    deprecated=True,
    include_in_schema=False,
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
    "/question-banks/personal",
    response_model=PersonalQuestionBankResponse,
    summary="List authenticated user's personal question bank (created_by == current_user AND visible)",
)
@router.get(
    "/question-bank",
    response_model=PersonalQuestionBankResponse,
    deprecated=True,
    include_in_schema=False,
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
    "/question-banks/personal/{question_id}",
    response_model=DeleteResponse,
    summary="Soft-hide a question from the creator's personal question bank",
)
@router.delete(
    "/question-bank/{question_id}",
    response_model=DeleteResponse,
    deprecated=True,
    include_in_schema=False,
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
    "/question-banks/personal/create-quiz",
    response_model=CreateQuizFromBankResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a practice quiz and start an attempt from selected personal bank questions (0 AI tokens)",
)
@router.post(
    "/question-bank/create-quiz",
    response_model=CreateQuizFromBankResponse,
    status_code=status.HTTP_201_CREATED,
    deprecated=True,
    include_in_schema=False,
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

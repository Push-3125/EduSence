"""Practice Attempts and Score Tracking API Router (TASK-M5-04 / US 2.15).

Adheres strictly to:
- Invariant 2: Router stays thin; delegates all logic to PracticeService. Never imports repositories.
- Invariant 6: Strict tenant isolation (scoped to authenticated user_id).
- Invariant 11: Subjective and essay-answer grading via GradingService.
- Standard Envelope: { success: true, data: ..., message: ... } for all successful responses.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel, Field

from app.core.security import get_current_active_user
from app.providers.gemini_adapter import (
    GeminiCircuitOpenError,
    GeminiRateLimitError,
    GeminiTimeoutError,
)
from app.services.auth_service import UserDTO
from app.services.export_service import (
    ExportAnswersLockedError,
    ExportFormat,
    ExportNotFoundError,
    ExportService,
    get_export_service,
)
from app.services.grading_service import (
    AnswerSubmissionDTO,
    AttemptAlreadyGradedError,
    AttemptCannotBeRegradedError,
    AttemptNotFoundError,
    AttemptResultDTO,
    InvalidSubmissionError,
    QuestionBankNotFoundError,
    QuotaExceededError,
    QuotaServiceUnavailableError,
)
from app.services.practice_service import (
    AttemptDetailDTO,
    AttemptFileDTO,
    AttemptFileNotFoundError,
    AttemptNotInProgressError,
    BankStatisticsDTO,
    ExamLockedError,
    FileLimitExceededError,
    FileTooLargeError,
    PracticeService,
    StartAttemptDTO,
    UnsupportedFileTypeError,
    get_practice_service,
)

router = APIRouter(prefix="/api/v1/practice", tags=["practice"])


# ---------------------------------------------------------------------------
# Request & Response Schemas
# ---------------------------------------------------------------------------


class StartAttemptResponse(BaseModel):
    """Standard envelope for starting a practice attempt."""

    success: bool = True
    data: StartAttemptDTO
    message: str = "Practice attempt started successfully."


class AttemptListResponse(BaseModel):
    """Standard envelope for listing practice attempts."""

    success: bool = True
    data: list[AttemptDetailDTO]
    message: str = "Practice attempts retrieved successfully."
    meta: dict[str, Any] | None = None


class AttemptDetailResponse(BaseModel):
    """Standard envelope for fetching a single practice attempt detail."""

    success: bool = True
    data: AttemptDetailDTO
    message: str = "Practice attempt retrieved successfully."


class SubmitAttemptRequest(BaseModel):
    """Request payload for submitting answers to a practice attempt."""

    answers: list[AnswerSubmissionDTO] = Field(
        default_factory=list,
        description="List of student answers submitted for evaluation",
    )


class SaveDraftRequest(BaseModel):
    """Request payload for auto-saving draft answers of an in-progress practice attempt."""

    answers: list[AnswerSubmissionDTO] = Field(
        default_factory=list,
        description="List of student draft answers to persist without grading",
    )


class SubmitAttemptResponse(BaseModel):
    """Standard envelope for submitting and grading a practice attempt."""

    success: bool = True
    data: AttemptResultDTO
    message: str = "Practice attempt submitted and graded successfully."


class BankStatisticsResponse(BaseModel):
    """Standard envelope for question bank practice statistics."""

    success: bool = True
    data: BankStatisticsDTO
    message: str = "Bank practice statistics retrieved successfully."


class AttemptFileUploadResponse(BaseModel):
    """Standard envelope for uploading an attempt file (NR-04)."""

    success: bool = True
    data: AttemptFileDTO
    message: str = "Tệp đính kèm bài làm đã được tải lên thành công."


class AttemptFileDeleteResponse(BaseModel):
    """Standard envelope for deleting an attempt file (NR-04)."""

    success: bool = True
    message: str = "Tệp đính kèm bài làm đã được xóa thành công."


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/banks/{bank_id}/attempts",
    response_model=StartAttemptResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start a new practice attempt",
)
async def start_attempt(
    bank_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    practice_service: Annotated[PracticeService, Depends(get_practice_service)],
    resume: Annotated[
        bool,
        Query(description="When true, resume the latest in_progress attempt for this bank if one exists"),
    ] = False,
) -> StartAttemptResponse:
    """Initialize a new practice attempt (or resume an existing in_progress attempt) on a question bank."""
    try:
        attempt_dto = await practice_service.start_attempt(
            user_id=current_user.id,
            bank_id=bank_id,
            resume_in_progress=resume,
        )
        return StartAttemptResponse(
            success=True,
            data=attempt_dto,
            message="Practice attempt started successfully.",
        )
    except QuestionBankNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ExamLockedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.get(
    "/attempts",
    response_model=AttemptListResponse,
    summary="List student's practice attempts",
)
async def list_attempts(
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    practice_service: Annotated[PracticeService, Depends(get_practice_service)],
    bank_id: Annotated[uuid.UUID | None, Query(description="Filter by question bank UUID")] = None,
    skip: Annotated[int, Query(ge=0, description="Offset items")] = 0,
    limit: Annotated[int, Query(ge=1, le=100, description="Limit items per page")] = 50,
) -> AttemptListResponse:
    """Retrieve practice attempts for the authenticated student."""
    attempts, total = await practice_service.list_attempts(
        user_id=current_user.id,
        bank_id=bank_id,
        skip=skip,
        limit=limit,
    )
    return AttemptListResponse(
        success=True,
        data=attempts,
        message="Practice attempts retrieved successfully.",
        meta={"total": total, "skip": skip, "limit": limit},
    )


@router.get(
    "/attempts/{attempt_id}",
    response_model=AttemptDetailResponse,
    summary="Get practice attempt details with questions and results",
)
async def get_attempt(
    attempt_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    practice_service: Annotated[PracticeService, Depends(get_practice_service)],
) -> AttemptDetailResponse:
    """Retrieve details, questions, and evaluated results for a practice attempt."""
    try:
        attempt = await practice_service.get_attempt(
            user_id=current_user.id,
            attempt_id=attempt_id,
        )
        return AttemptDetailResponse(
            success=True,
            data=attempt,
            message="Practice attempt retrieved successfully.",
        )
    except AttemptNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.patch(
    "/attempts/{attempt_id}/draft",
    response_model=AttemptDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Save draft answers for an in-progress practice attempt",
)
async def save_attempt_draft(
    attempt_id: uuid.UUID,
    body: SaveDraftRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    practice_service: Annotated[PracticeService, Depends(get_practice_service)],
) -> AttemptDetailResponse:
    """Auto-save student's draft answers without submitting or grading."""
    try:
        attempt = await practice_service.save_draft_answers(
            user_id=current_user.id,
            attempt_id=attempt_id,
            answers=body.answers,
        )
        return AttemptDetailResponse(
            success=True,
            data=attempt,
            message="Đã lưu nháp bài làm thành công.",
        )
    except AttemptNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except AttemptNotInProgressError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except InvalidSubmissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc


@router.post(
    "/attempts/{attempt_id}/submit",
    response_model=SubmitAttemptResponse,
    status_code=status.HTTP_200_OK,
    responses={
        200: {
            "model": SubmitAttemptResponse,
            "description": "Attempt submitted and graded synchronously (e.g. objective questions only)",
        },
        202: {
            "model": SubmitAttemptResponse,
            "description": "Attempt submitted and queued for asynchronous AI essay grading",
        },
    },
    summary="Submit answers and receive graded evaluation",
)
async def submit_attempt(
    attempt_id: uuid.UUID,
    body: SubmitAttemptRequest,
    response: Response,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    practice_service: Annotated[PracticeService, Depends(get_practice_service)],
) -> SubmitAttemptResponse:
    """Submit student answers to an attempt, evaluate objective & essay questions, and return score."""
    try:
        result = await practice_service.submit_attempt(
            user_id=current_user.id,
            attempt_id=attempt_id,
            answers=body.answers,
            plan_code=current_user.current_plan_code,
        )
        if result.status == "grading":
            response.status_code = status.HTTP_202_ACCEPTED
            msg = "Practice attempt submitted; essay questions are queued for AI grading."
        elif result.status == "pending_regrade":
            response.status_code = status.HTTP_202_ACCEPTED
            msg = (
                "Bài làm đã được lưu. Các câu trắc nghiệm và câu trả lời ngắn đã được chấm tức thì; "
                "câu tự luận được gắn trạng thái Chờ chấm lại (pending_regrade) do hệ thống AI tạm gián đoạn."
            )
        else:
            response.status_code = status.HTTP_200_OK
            msg = "Practice attempt submitted and graded successfully."
        return SubmitAttemptResponse(
            success=True,
            data=result,
            message=msg,
        )
    except AttemptNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except AttemptAlreadyGradedError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except InvalidSubmissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    except QuotaExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Daily AI grading quota limit reached.",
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
            detail="AI service timed out while grading answers.",
        ) from exc


@router.post(
    "/attempts/{attempt_id}/regrade",
    response_model=SubmitAttemptResponse,
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        202: {
            "model": SubmitAttemptResponse,
            "description": "Practice attempt successfully re-queued for asynchronous AI grading",
        },
        400: {
            "description": "Attempt is not in a failed state and cannot be regraded",
        },
        404: {
            "description": "Attempt not found or user lacks ownership",
        },
    },
    summary="Regrade failed practice attempt",
    description="Trigger asynchronous re-evaluation of an attempt that previously encountered a grading failure.",
)
async def regrade_attempt(
    attempt_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    practice_service: Annotated[PracticeService, Depends(get_practice_service)],
) -> SubmitAttemptResponse:
    """Trigger re-evaluation of an essay practice attempt in 'grading_failed' status."""
    try:
        result = await practice_service.regrade_attempt(
            user_id=current_user.id,
            attempt_id=attempt_id,
            plan_code=current_user.current_plan_code,
        )
        return SubmitAttemptResponse(
            success=True,
            data=result,
            message="Practice attempt queued for regrading.",
        )
    except AttemptNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except AttemptCannotBeRegradedError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except QuotaExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Daily AI grading quota limit reached.",
        ) from exc
    except QuotaServiceUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Quota service temporarily unavailable (fail-closed).",
        ) from exc


@router.get(
    "/banks/{bank_id}/statistics",
    response_model=BankStatisticsResponse,
    summary="Get question bank practice statistics",
)
async def get_bank_statistics(
    bank_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    practice_service: Annotated[PracticeService, Depends(get_practice_service)],
) -> BankStatisticsResponse:
    """Retrieve aggregate practice performance metrics for a question bank."""
    try:
        stats = await practice_service.get_bank_statistics(
            user_id=current_user.id,
            bank_id=bank_id,
        )
        return BankStatisticsResponse(
            success=True,
            data=stats,
            message="Bank practice statistics retrieved successfully.",
        )
    except QuestionBankNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ExamLockedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post(
    "/attempts/{attempt_id}/files",
    response_model=AttemptFileUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and attach file to practice question (NR-04)",
    description="Attach a document or image file (max 20 MB, max 3 files per question) to a question in an in-progress attempt.",
)
async def upload_attempt_file(
    attempt_id: uuid.UUID,
    question_id: Annotated[uuid.UUID, Form(description="Target question UUID")],
    file: Annotated[UploadFile, File(description="File payload to upload")],
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    practice_service: Annotated[PracticeService, Depends(get_practice_service)],
) -> AttemptFileUploadResponse:
    """Attach a student file submission to an in_progress practice question."""
    try:
        file_bytes = await file.read()
        dto = await practice_service.upload_attempt_file(
            user_id=current_user.id,
            attempt_id=attempt_id,
            question_id=question_id,
            file_name=file.filename or "attachment",
            file_bytes=file_bytes,
            raw_content_type=file.content_type,
        )
        return AttemptFileUploadResponse(
            success=True,
            data=dto,
            message="Tải tệp đính kèm lên thành công.",
        )
    except AttemptNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except AttemptNotInProgressError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except InvalidSubmissionError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except FileLimitExceededError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except FileTooLargeError as exc:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=str(exc)) from exc
    except UnsupportedFileTypeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.delete(
    "/attempts/{attempt_id}/files/{file_id}",
    response_model=AttemptFileDeleteResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete an attached attempt file (NR-04)",
    description="Remove an attached file and delete its backing storage in MinIO. Only allowed when attempt is in_progress.",
)
async def delete_attempt_file(
    attempt_id: uuid.UUID,
    file_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    practice_service: Annotated[PracticeService, Depends(get_practice_service)],
) -> AttemptFileDeleteResponse:
    """Delete an attached attempt file and remove it from MinIO storage."""
    try:
        await practice_service.delete_attempt_file(
            user_id=current_user.id,
            attempt_id=attempt_id,
            file_id=file_id,
        )
        return AttemptFileDeleteResponse(
            success=True,
            message="Xóa tệp đính kèm thành công.",
        )
    except AttemptNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except AttemptFileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except AttemptNotInProgressError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get(
    "/attempts/{attempt_id}/files/{file_id}/download",
    summary="Download attached attempt file",
    description="Download the binary contents of an attached practice attempt file with strict ownership enforcement.",
)
async def download_attempt_file(
    attempt_id: uuid.UUID,
    file_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    practice_service: Annotated[PracticeService, Depends(get_practice_service)],
) -> Response:
    """Stream binary file contents for an attached practice file."""
    try:
        file_bytes, file_name, file_type = await practice_service.get_attempt_file_download(
            user_id=current_user.id,
            attempt_id=attempt_id,
            file_id=file_id,
        )
        return Response(
            content=file_bytes,
            media_type=file_type,
            headers={"Content-Disposition": f'attachment; filename="{file_name}"'},
        )
    except AttemptNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except AttemptFileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/attempts/{attempt_id}/export",
    summary="Export graded practice attempt review as DOCX (YC 10)",
    description="Exports student answers, per-question scores, confidence badges, rubric feedback, and reference answers in DOCX format.",
)
async def export_practice_attempt(
    attempt_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    export_service: Annotated[ExportService, Depends(get_export_service)],
    format: ExportFormat = Query(default="docx", description="Output format: 'docx'"),
) -> Response:
    """Export student's practice attempt review strictly scoped to authenticated user."""
    if format != "docx":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Hiện tại chỉ hỗ trợ xuất bản xem lại bài làm định dạng DOCX.",
        )
    try:
        exported = await export_service.export_practice_attempt(
            user_id=current_user.id,
            attempt_id=attempt_id,
            fmt=format,
        )
        return Response(
            content=exported.content,
            media_type=exported.media_type,
            headers={"Content-Disposition": f'attachment; filename="{exported.filename}"'},
        )
    except ExportNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ExportAnswersLockedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

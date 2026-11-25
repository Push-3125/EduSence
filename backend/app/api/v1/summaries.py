"""Summaries API router for progress-based document AI summarization (US 2.14 / US 2.15).

Adheres strictly to:
- Invariant 2: Router stays thin; delegates all logic to SummaryService. Never imports repositories.
- Invariant 6: Strict tenant isolation (scoped to authenticated user_id).
- Invariant 7: Handles QuotaExceededError (429) and QuotaServiceUnavailableError (503 fail-closed).
- Standard Envelope: { success: true, data: ..., message: ... } for all successful responses.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field, field_validator
from pydantic_core import PydanticCustomError

from app.core.security import get_current_active_user
from app.providers.gemini_adapter import (
    GeminiCircuitOpenError,
    GeminiRateLimitError,
    GeminiTimeoutError,
)
from app.services.auth_service import UserDTO
from app.services.summary_service import (
    DEFAULT_SCOPE_MODE,
    MAX_SUMMARY_CONTENT_CHARS,
    DocumentNotFoundError,
    EditedSummaryOverwriteConfirmationError,
    EmptyDocumentError,
    InvalidSummaryContentError,
    InvalidSummaryScopeError,
    InvalidSummaryTypeError,
    JobDTO,
    QuotaExceededError,
    QuotaServiceUnavailableError,
    SummaryDTO,
    SummaryNotFoundError,
    SummaryService,
    get_summary_service,
)

router = APIRouter(prefix="/api/v1", tags=["summaries"])


# ---------------------------------------------------------------------------
# Schemas & Response Envelopes
# ---------------------------------------------------------------------------


class SummaryCreateRequest(BaseModel):
    """Request body schema for creating a progress-based summary."""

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
    overwrite_edited: bool = Field(
        default=False,
        description="Explicit confirmation to overwrite a manually edited summary (is_edited=true)",
    )
    summary_type: str | None = Field(
        default=None,
        description="Discontinued legacy depth option ('brief'/'general' are rejected)",
    )


class SummaryUpdateRequest(BaseModel):
    """Payload schema for inline editing of a document, cluster, or outline summary."""

    content: str = Field(
        ...,
        min_length=1,
        max_length=MAX_SUMMARY_CONTENT_CHARS,
        description="Updated Markdown or plain-text summary content",
    )

    @field_validator("content")
    @classmethod
    def validate_non_empty_content(cls, value: str) -> str:
        """Reject whitespace-only summary updates while preserving Markdown formatting."""
        cleaned = value.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n").strip()
        if not cleaned:
            raise PydanticCustomError(
                "value_error",
                "Summary content cannot be empty or whitespace.",
            )
        return cleaned


class SummaryResponse(BaseModel):
    """Standardized API single summary response envelope."""

    success: bool = True
    data: SummaryDTO
    message: str = "Summary generated successfully."


class SummaryListResponse(BaseModel):
    """Standardized API list response envelope for summaries."""

    success: bool = True
    data: list[SummaryDTO]
    message: str = "Summaries retrieved successfully."


class JobResponse(BaseModel):
    """Standardized API response envelope for background jobs."""

    success: bool = True
    data: JobDTO
    message: str = "Summary generation job queued."


class DeleteSummaryResponse(BaseModel):
    """Standardized API response envelope for summary deletion."""

    success: bool = True
    data: Any | None = None
    message: str = "Summary deleted successfully."


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/documents/{document_id}/summaries",
    response_model=SummaryResponse | JobResponse,
    summary="Generate progress-based summary (chapter_current, chapter_cluster, document_outline)",
)
async def create_document_summary(
    document_id: uuid.UUID,
    response: Response,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    summary_service: Annotated[SummaryService, Depends(get_summary_service)],
    async_mode: bool = Query(
        False, description="Whether to queue processing in background Celery worker"
    ),
    scope_mode: str = Query(
        DEFAULT_SCOPE_MODE,
        description="Progress scope mode ('chapter_current', 'chapter_cluster', or 'document_outline')",
    ),
    chapter_id: uuid.UUID | None = Query(
        None,
        description="Optional chapter UUID for 'chapter_current'",
    ),
    overwrite_edited: bool = Query(
        False,
        description="Explicit confirmation to overwrite an edited summary",
    ),
    summary_type: str | None = Query(
        None,
        description="Discontinued legacy depth option; 'brief' and 'general' are rejected",
    ),
    body: SummaryCreateRequest | None = None,
) -> SummaryResponse | JobResponse:
    """Generate or queue a fixed exam-focused summary according to the student's study progress."""
    resolved_scope_mode = (
        body.scope_mode
        if (body is not None and "scope_mode" in body.model_fields_set)
        else scope_mode
    )
    resolved_legacy_type = (
        body.summary_type
        if (body is not None and body.summary_type is not None)
        else summary_type
    )
    resolved_chapter_id = (
        body.chapter_id
        if (body is not None and body.chapter_id is not None)
        else chapter_id
    )
    resolved_chapter_ids = (
        body.chapter_ids
        if (body is not None and body.chapter_ids is not None)
        else None
    )
    resolved_overwrite = (
        bool(body.overwrite_edited)
        if (body is not None and "overwrite_edited" in body.model_fields_set)
        else overwrite_edited
    )

    try:
        if async_mode:
            job = await summary_service.create_async_summary_job(
                user_id=current_user.id,
                document_id=document_id,
                summary_type=resolved_legacy_type,
                plan_code=current_user.current_plan_code,
                scope_mode=resolved_scope_mode,
                chapter_id=resolved_chapter_id,
                chapter_ids=resolved_chapter_ids,
                overwrite_edited=resolved_overwrite,
            )
            response.status_code = status.HTTP_202_ACCEPTED
            return JobResponse(
                success=True,
                data=job,
                message="Summary generation job queued.",
            )

        summary = await summary_service.generate_summary(
            user_id=current_user.id,
            document_id=document_id,
            summary_type=resolved_legacy_type,
            plan_code=current_user.current_plan_code,
            scope_mode=resolved_scope_mode,
            chapter_id=resolved_chapter_id,
            chapter_ids=resolved_chapter_ids,
            overwrite_edited=resolved_overwrite,
        )
        response.status_code = status.HTTP_201_CREATED
        return SummaryResponse(
            success=True,
            data=summary,
            message="Summary generated successfully.",
        )
    except DocumentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except EditedSummaryOverwriteConfirmationError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except (InvalidSummaryScopeError, InvalidSummaryTypeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except EmptyDocumentError as exc:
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


@router.get(
    "/documents/{document_id}/summaries",
    response_model=SummaryListResponse,
    summary="List all summaries for a study document",
)
async def list_document_summaries(
    document_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    summary_service: Annotated[SummaryService, Depends(get_summary_service)],
) -> SummaryListResponse:
    """Retrieve all previously generated summaries for a study document."""
    try:
        summaries = await summary_service.list_document_summaries(
            user_id=current_user.id,
            document_id=document_id,
        )
        return SummaryListResponse(
            success=True,
            data=summaries,
            message="Summaries retrieved successfully.",
        )
    except DocumentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/summaries/{summary_id}",
    response_model=SummaryResponse,
    summary="Get single summary details",
)
async def get_summary(
    summary_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    summary_service: Annotated[SummaryService, Depends(get_summary_service)],
) -> SummaryResponse:
    """Retrieve full content and metadata of a specific document summary."""
    try:
        summary = await summary_service.get_summary(
            user_id=current_user.id,
            summary_id=summary_id,
        )
        return SummaryResponse(
            success=True,
            data=summary,
            message="Summary retrieved successfully.",
        )
    except SummaryNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.patch(
    "/summaries/{summary_id}",
    response_model=SummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Update document summary content inline (0 AI tokens)",
)
async def update_summary(
    summary_id: uuid.UUID,
    payload: SummaryUpdateRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    summary_service: Annotated[SummaryService, Depends(get_summary_service)],
) -> SummaryResponse:
    """Overwrite a summary's Markdown content directly and set is_edited=true."""
    try:
        updated = await summary_service.update_summary(
            user_id=current_user.id,
            summary_id=summary_id,
            content=payload.content,
        )
        return SummaryResponse(
            success=True,
            data=updated,
            message="Summary updated successfully.",
        )
    except SummaryNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidSummaryContentError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.delete(
    "/summaries/{summary_id}",
    response_model=DeleteSummaryResponse,
    summary="Delete a document summary",
)
async def delete_summary(
    summary_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    summary_service: Annotated[SummaryService, Depends(get_summary_service)],
) -> DeleteSummaryResponse:
    """Delete a document summary ensuring strict tenant ownership."""
    try:
        await summary_service.delete_summary(
            user_id=current_user.id,
            summary_id=summary_id,
        )
        return DeleteSummaryResponse(
            success=True,
            data=None,
            message="Summary deleted successfully.",
        )
    except SummaryNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

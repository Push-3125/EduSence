"""Pydantic request and response schemas for practice API."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.services.grading_service import AnswerSubmissionDTO, AttemptResultDTO
from app.services.practice_service import (
    AttemptDetailDTO,
    AttemptFileDTO,
    BankStatisticsDTO,
    StartAttemptDTO,
)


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


__all__ = [
    "StartAttemptResponse",
    "AttemptListResponse",
    "AttemptDetailResponse",
    "SubmitAttemptRequest",
    "SubmitAttemptResponse",
    "BankStatisticsResponse",
    "AttemptFileUploadResponse",
    "AttemptFileDeleteResponse",
]

"""Pydantic request and response schemas for jobs API (P6.1 [H18]: DTOs live in schemas)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class JobDTO(BaseModel):
    """Data Transfer Object representing a background job with Map-Reduce progress (YC 2)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID | None = None
    job_type: str = "document_summarization"
    status: str
    progress_percent: int = 0
    completed_batches: int = 0
    total_batches: int = 0
    current_stage: str | None = None
    result_payload: dict[str, Any] | None = None
    error_code: str | None = None
    error_message: str | None = None
    queued_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None

    @classmethod
    def from_orm(cls, job: Any) -> JobDTO:
        payload = job.result_payload if isinstance(job.result_payload, dict) else {}
        return cls(
            id=job.id,
            user_id=job.user_id,
            job_type=job.job_type,
            status=job.api_status,
            progress_percent=job.progress_percent,
            completed_batches=int(payload.get("completed_batches", 0) or 0),
            total_batches=int(payload.get("total_batches", 0) or 0),
            current_stage=payload.get("current_stage"),
            result_payload=job.result_payload,
            error_code=job.error_code,
            error_message=job.error_message,
            queued_at=job.queued_at,
            started_at=job.started_at,
            completed_at=job.completed_at,
        )


class JobStatusResponse(BaseModel):
    """Standardized API response envelope for background job status."""

    success: bool = True
    data: JobDTO
    message: str = "Job status retrieved successfully."


__all__ = [
    "JobDTO",
    "JobStatusResponse",
]

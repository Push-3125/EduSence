"""Pydantic request and response schemas for jobs API."""

from __future__ import annotations

from pydantic import BaseModel

from app.services.summary_service import JobDTO


class JobStatusResponse(BaseModel):
    """Standardized API response envelope for background job status."""

    success: bool = True
    data: JobDTO
    message: str = "Job status retrieved successfully."


__all__ = [
    "JobStatusResponse",
]

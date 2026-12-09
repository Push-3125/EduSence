"""Pydantic request and response schemas for admin_system API."""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, Field


class StorageMimeTypeData(BaseModel):
    """Storage metrics grouped by MIME type."""

    mime_type: str
    count: int
    total_bytes: int


class StorageStatusData(BaseModel):
    """Storage document counts grouped by processing status."""

    status: str
    count: int


class SystemStorageData(BaseModel):
    """System-wide document storage and vector chunk representation."""

    total_documents: int
    total_bytes: int
    average_bytes: float
    total_chunks: int
    embedded_chunks: int
    by_mime_type: list[StorageMimeTypeData]
    by_status: list[StorageStatusData]


class TopStorageUserData(BaseModel):
    """Top student storage consumer representation."""

    user_id: uuid.UUID
    email: str
    full_name: str
    document_count: int
    total_bytes: int


class JobTaskTypeData(BaseModel):
    """Background job telemetry grouped by task type."""

    task_type: str
    count: int


class JobStatusData(BaseModel):
    """Background job telemetry grouped by status."""

    status: str
    count: int


class SystemJobsData(BaseModel):
    """Background Celery job execution telemetry representation."""

    days: int
    total_jobs: int
    completed_jobs: int
    failed_jobs: int
    running_jobs: int
    queued_jobs: int
    cancelled_jobs: int
    failure_rate: float
    worker_status: str
    by_task_type: list[JobTaskTypeData]
    by_status: list[JobStatusData]


class SystemOverviewData(BaseModel):
    """Unified system dashboard metrics representation."""

    total_users: int
    active_users: int
    total_documents: int
    total_bytes: int
    total_chunks: int
    embedded_chunks: int
    total_ai_requests: int
    total_jobs: int


class SystemOverviewResponse(BaseModel):
    """Standard envelope for system overview dashboard."""

    success: bool = True
    data: SystemOverviewData
    meta: dict[str, Any] = Field(default_factory=dict)
    message: str = "System overview retrieved successfully."


class SystemStorageResponse(BaseModel):
    """Standard envelope for document and vector storage telemetry."""

    success: bool = True
    data: SystemStorageData
    meta: dict[str, Any] = Field(default_factory=dict)
    message: str = "System storage report retrieved successfully."


class TopStorageUsersResponse(BaseModel):
    """Standard envelope for top students by storage volume."""

    success: bool = True
    data: list[TopStorageUserData]
    meta: dict[str, Any] = Field(default_factory=dict)
    message: str = "Top storage users retrieved successfully."


class SystemJobsResponse(BaseModel):
    """Standard envelope for background Celery jobs telemetry."""

    success: bool = True
    data: SystemJobsData
    meta: dict[str, Any] = Field(default_factory=dict)
    message: str = "System jobs telemetry report retrieved successfully."


__all__ = [
    "StorageMimeTypeData",
    "StorageStatusData",
    "SystemStorageData",
    "TopStorageUserData",
    "JobTaskTypeData",
    "JobStatusData",
    "SystemJobsData",
    "SystemOverviewData",
    "SystemOverviewResponse",
    "SystemStorageResponse",
    "TopStorageUsersResponse",
    "SystemJobsResponse",
]

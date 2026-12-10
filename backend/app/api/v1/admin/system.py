"""Admin system storage and background job resource reports API endpoints (US 2.24 / TASK-M6-06).

Adheres strictly to:
- Invariant 2: Router stays thin; no business logic or raw SQL in router.
- Invariant 6: Strict RBAC on admin endpoints (require_admin).
- Standard envelope: {"success": true, "data": ..., "meta": ..., "message": ...}.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from app.api.v1.admin.users import require_admin
from app.schemas.admin_system import (
    JobStatusData,
    JobTaskTypeData,
    StorageMimeTypeData,
    StorageStatusData,
    SystemJobsData,
    SystemJobsResponse,
    SystemOverviewData,
    SystemOverviewResponse,
    SystemStorageData,
    SystemStorageResponse,
    TopStorageUserData,
    TopStorageUsersResponse,
)
from app.services.admin_service import (
    AdminActionError,
    AdminSystemService,
    get_admin_system_service,
)
from app.services.auth_service import UserDTO

router = APIRouter(prefix="/api/v1/admin/system", tags=["admin-system"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Standard Envelopes
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get(
    "/overview",
    response_model=SystemOverviewResponse,
    summary="Get unified system dashboard overview",
)
async def get_system_overview(
    admin: Annotated[UserDTO, Depends(require_admin)],
    service: Annotated[AdminSystemService, Depends(get_admin_system_service)],
) -> SystemOverviewResponse:
    """Return unified high-level system metrics."""
    overview = await service.get_system_overview()
    return SystemOverviewResponse(
        data=SystemOverviewData(
            total_users=overview.total_users,
            active_users=overview.active_users,
            total_documents=overview.total_documents,
            total_bytes=overview.total_bytes,
            total_chunks=overview.total_chunks,
            embedded_chunks=overview.embedded_chunks,
            total_ai_requests=overview.total_ai_requests,
            total_jobs=overview.total_jobs,
        ),
        meta={"generated_at": datetime.now(UTC).isoformat()},
    )


@router.get(
    "/storage",
    response_model=SystemStorageResponse,
    summary="Get document storage & vector database metrics",
)
async def get_system_storage(
    admin: Annotated[UserDTO, Depends(require_admin)],
    service: Annotated[AdminSystemService, Depends(get_admin_system_service)],
) -> SystemStorageResponse:
    """Return detailed system storage and vector chunk breakdown."""
    report = await service.get_storage_report()
    return SystemStorageResponse(
        data=SystemStorageData(
            total_documents=report.total_documents,
            total_bytes=report.total_bytes,
            average_bytes=report.average_bytes,
            total_chunks=report.total_chunks,
            embedded_chunks=report.embedded_chunks,
            by_mime_type=[
                StorageMimeTypeData(
                    mime_type=m.mime_type,
                    count=m.count,
                    total_bytes=m.total_bytes,
                )
                for m in report.by_mime_type
            ],
            by_status=[
                StorageStatusData(
                    status=s.status,
                    count=s.count,
                )
                for s in report.by_status
            ],
        ),
        meta={"generated_at": datetime.now(UTC).isoformat()},
    )


@router.get(
    "/storage/top-users",
    response_model=TopStorageUsersResponse,
    summary="Get top students by storage consumption",
)
async def get_top_storage_users(
    admin: Annotated[UserDTO, Depends(require_admin)],
    service: Annotated[AdminSystemService, Depends(get_admin_system_service)],
    limit: int = Query(
        10,
        ge=1,
        le=100,
        description="Maximum number of students to return (1..100)",
    ),
) -> TopStorageUsersResponse:
    """Return ranked list of students with the largest stored file volume."""
    users = await service.get_top_storage_users(limit=limit)
    return TopStorageUsersResponse(
        data=[
            TopStorageUserData(
                user_id=u.user_id,
                email=u.email,
                full_name=u.full_name,
                document_count=u.document_count,
                total_bytes=u.total_bytes,
            )
            for u in users
        ],
        meta={
            "total_returned": len(users),
            "limit": limit,
            "generated_at": datetime.now(UTC).isoformat(),
        },
    )


@router.get(
    "/jobs",
    response_model=SystemJobsResponse,
    summary="Get background Celery job execution telemetry",
)
async def get_system_jobs(
    admin: Annotated[UserDTO, Depends(require_admin)],
    service: Annotated[AdminSystemService, Depends(get_admin_system_service)],
    days: int = Query(
        30,
        ge=1,
        le=365,
        description="Lookback window in days (1..365)",
    ),
) -> SystemJobsResponse:
    """Return background Celery job execution telemetry and failure rates."""
    jobs_report = await service.get_jobs_report(days=days)
    return SystemJobsResponse(
        data=SystemJobsData(
            days=jobs_report.days,
            total_jobs=jobs_report.total_jobs,
            completed_jobs=jobs_report.completed_jobs,
            failed_jobs=jobs_report.failed_jobs,
            running_jobs=jobs_report.running_jobs,
            queued_jobs=jobs_report.queued_jobs,
            cancelled_jobs=jobs_report.cancelled_jobs,
            failure_rate=jobs_report.failure_rate,
            worker_status=jobs_report.worker_status,
            by_task_type=[
                JobTaskTypeData(task_type=t.task_type, count=t.count)
                for t in jobs_report.by_task_type
            ],
            by_status=[
                JobStatusData(status=s.status, count=s.count)
                for s in jobs_report.by_status
            ],
        ),
        meta={
            "days": days,
            "generated_at": datetime.now(UTC).isoformat(),
        },
    )


class JobRetryResponse(BaseModel):
    """Standard envelope returned when an admin retries a failed background job."""

    success: bool = True
    data: dict[str, Any]
    message: str = "Background job queued for retry."


class PaymentsReportResponse(BaseModel):
    """Standard envelope returned for SePay payment reconciliation report."""

    success: bool = True
    data: dict[str, Any]
    meta: dict[str, Any]
    message: str = "SePay payment reconciliation report retrieved successfully."


@router.post(
    "/jobs/{job_id}/retry",
    response_model=JobRetryResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Retry a failed background job (Admin only)",
)
async def retry_failed_job(
    job_id: uuid.UUID,
    admin: Annotated[UserDTO, Depends(require_admin)],
    service: Annotated[AdminSystemService, Depends(get_admin_system_service)],
) -> dict[str, Any]:
    """Reset a failed background job to queued and re-enqueue it via TaskQueueClient."""
    _ = admin
    try:
        data = await service.retry_failed_job(job_id=job_id)
    except AdminActionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {
        "success": True,
        "data": data,
        "message": "Background job queued for retry.",
    }


@router.get(
    "/payments",
    response_model=PaymentsReportResponse,
    status_code=status.HTTP_200_OK,
    summary="Get SePay revenue and webhook reconciliation metrics (Admin only)",
)
async def get_payments_report(
    admin: Annotated[UserDTO, Depends(require_admin)],
    service: Annotated[AdminSystemService, Depends(get_admin_system_service)],
    days: int = Query(30, ge=1, le=365, description="Lookback window in days (1..365)"),
) -> dict[str, Any]:
    """Return aggregated SePay revenue, transaction statuses, and needs_review counts."""
    _ = admin
    try:
        report = await service.get_payments_report(days=days)
    except AdminActionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {
        "success": True,
        "data": report,
        "meta": {"days": days, "generated_at": datetime.now(UTC).isoformat()},
        "message": "SePay payment reconciliation report retrieved successfully.",
    }


admin_ops_router = APIRouter(prefix="/api/v1/admin", tags=["admin-system"])


@admin_ops_router.post(
    "/jobs/{job_id}/retry",
    response_model=JobRetryResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Retry a failed background job (canonical /admin/jobs/{id}/retry)",
    include_in_schema=False,
)
async def retry_failed_job_alias(
    job_id: uuid.UUID,
    admin: Annotated[UserDTO, Depends(require_admin)],
    service: Annotated[AdminSystemService, Depends(get_admin_system_service)],
) -> dict[str, Any]:
    return await retry_failed_job(job_id=job_id, admin=admin, service=service)


@admin_ops_router.get(
    "/payments",
    response_model=PaymentsReportResponse,
    status_code=status.HTTP_200_OK,
    summary="Get SePay revenue and reconciliation report (canonical /admin/payments)",
    include_in_schema=False,
)
async def get_payments_report_alias(
    admin: Annotated[UserDTO, Depends(require_admin)],
    service: Annotated[AdminSystemService, Depends(get_admin_system_service)],
    days: int = Query(30, ge=1, le=365, description="Lookback window in days (1..365)"),
) -> dict[str, Any]:
    return await get_payments_report(admin=admin, service=service, days=days)

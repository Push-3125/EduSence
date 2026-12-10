"""Admin user management service handling student listing, details, suspension/activation, and plan overrides (US
2.22).
"""

from __future__ import annotations

import logging
import math
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import Depends

from app.repositories.ai_usage_repo import (
    AIUsageRepository,
    SystemAnalyticsResult,
    get_ai_usage_repo,
)
from app.repositories.audit_repo import AuditRepository, get_audit_repo
from app.repositories.chunk_repo import DocumentChunkRepository, get_chunk_repo
from app.repositories.document_repo import DocumentRepository, get_document_repo
from app.repositories.job_repo import JobRepository, get_job_repo
from app.repositories.payment_repo import PaymentRepository, get_payment_repo
from app.repositories.quota_repo import (
    QuotaPolicyNotFoundError,
    QuotaPolicyRepository,
    get_quota_repo,
)
from app.repositories.user_repo import User, UserRepository, get_user_repo
from app.services.auth_service import UserDTO
from app.services.quota_service import AIQuotaService, get_quota_service

logger = logging.getLogger(__name__)


class AdminServiceError(Exception):
    """Base exception for admin user management service operations."""


class AdminUserNotFoundError(AdminServiceError):
    """Raised when a student account is not found or does not have student role."""


class AdminActionError(AdminServiceError):
    """Raised when an admin action violates business rules (e.g. self-suspension)."""


class AdminForbiddenActionError(AdminServiceError):
    """Raised when an admin attempts a forbidden action (e.g. deleting an admin account)."""


# ---------------------------------------------------------------------------
# DTOs
# ---------------------------------------------------------------------------


@dataclass
class StudentProfileDTO:
    """Decoupled DTO representing a student profile."""

    id: uuid.UUID | None
    user_id: uuid.UUID
    full_name: str
    display_name: str | None = None
    avatar_url: str | None = None
    phone_number: str | None = None
    university: str | None = None
    major: str | None = None
    academic_year: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class StudentSubscriptionDTO:
    """Decoupled DTO representing a student's active subscription information."""

    id: uuid.UUID | None
    plan_code: str
    plan_name: str
    status: str
    starts_at: datetime | None
    ends_at: datetime | None
    is_active: bool
    days_remaining: int = 0


@dataclass
class StudentListItemDTO:
    """Decoupled DTO for student summary in paginated lists."""

    id: uuid.UUID
    email: str
    full_name: str
    display_name: str | None
    avatar_url: str | None
    is_active: bool
    is_email_verified: bool
    current_plan_code: str
    roles: list[str]
    university: str | None
    major: str | None
    created_at: datetime
    last_login_at: datetime | None


@dataclass
class StudentDetailDTO:
    """Decoupled DTO containing full student account details, profile, and subscription."""

    id: uuid.UUID
    email: str
    full_name: str
    display_name: str | None
    avatar_url: str | None
    is_active: bool
    is_email_verified: bool
    current_plan_code: str
    roles: list[str]
    created_at: datetime
    updated_at: datetime
    last_login_at: datetime | None
    profile: StudentProfileDTO | None
    subscription: StudentSubscriptionDTO | None


@dataclass
class PaginatedStudentsDTO:
    """Paginated collection of student accounts with metadata."""

    items: list[StudentListItemDTO]
    total_count: int
    page: int
    page_size: int
    total_pages: int


@dataclass
class QuotaPolicyDTO:
    """Decoupled DTO representing a subscription plan quota policy."""

    id: uuid.UUID
    plan_id: uuid.UUID
    plan_code: str
    plan_name: str
    request_limit_per_day: int
    token_limit_per_day: int | None
    warning_threshold_percent: int
    updated_by: uuid.UUID | None
    updater_email: str | None
    created_at: datetime
    updated_at: datetime


@dataclass
class TopAIUserDTO:
    """Decoupled DTO representing a top AI consumer."""

    user_id: uuid.UUID
    email: str
    full_name: str
    total_requests: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_cost: float


@dataclass
class TelemetryLogItemDTO:
    """Decoupled DTO representing an AI usage telemetry log entry."""

    id: uuid.UUID
    user_id: uuid.UUID
    conversation_id: uuid.UUID | None
    message_id: uuid.UUID | None
    feature: str
    provider: str
    model_name: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_cost: float
    latency_ms: int | None
    request_status: str
    error_message: str | None
    created_at: datetime


@dataclass
class PaginatedTelemetryLogsDTO:
    """Paginated collection of AI telemetry logs with pagination metadata."""

    items: list[TelemetryLogItemDTO]
    total_count: int
    page: int
    page_size: int
    total_pages: int


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------


class AdminUserService:
    """Service handling administrator operations on student accounts."""

    def __init__(
        self,
        user_repo: UserRepository,
        audit_repo: AuditRepository,
        payment_repo: PaymentRepository,
    ) -> None:
        self.user_repo = user_repo
        self.audit_repo = audit_repo
        self.payment_repo = payment_repo

    async def list_students(
        self,
        page: int = 1,
        page_size: int = 20,
        search: str | None = None,
        is_active: bool | None = None,
        plan_code: str | None = None,
    ) -> PaginatedStudentsDTO:
        """Fetch a paginated list of students with optional search and filters."""
        users, total_count = await self.user_repo.list_users(
            page=page,
            page_size=page_size,
            search=search,
            is_active=is_active,
            plan_code=plan_code,
            role_name="student",
        )

        total_pages = math.ceil(total_count / page_size) if total_count > 0 else 0

        items: list[StudentListItemDTO] = []
        for user in users:
            full_name = user.profile.full_name if user.profile else user.email
            display_name = user.profile.display_name if user.profile else None
            avatar_url = user.profile.avatar_url if user.profile else None
            university = user.profile.university if user.profile else None
            major = user.profile.major if user.profile else None
            roles = [r.name for r in (user.roles or [])]

            items.append(
                StudentListItemDTO(
                    id=user.id,
                    email=user.email,
                    full_name=full_name,
                    display_name=display_name,
                    avatar_url=avatar_url,
                    is_active=user.is_active,
                    is_email_verified=user.is_email_verified,
                    current_plan_code=user.current_plan_code,
                    roles=roles,
                    university=university,
                    major=major,
                    created_at=user.created_at,
                    last_login_at=user.last_login_at,
                )
            )

        return PaginatedStudentsDTO(
            items=items,
            total_count=total_count,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def get_student_detail(self, student_id: uuid.UUID) -> StudentDetailDTO:
        """Fetch comprehensive details for a specific student account.

        Raises:
            AdminUserNotFoundError: If student is not found or not assigned the student role.
        """
        user = await self.user_repo.get_by_id(student_id)
        if not user:
            raise AdminUserNotFoundError(f"Student with ID '{student_id}' not found.")

        roles = [r.name.lower() for r in (user.roles or [])]
        if "student" not in roles:
            raise AdminUserNotFoundError(f"User with ID '{student_id}' is not a student.")

        profile_dto: StudentProfileDTO | None = None
        if user.profile:
            profile_dto = StudentProfileDTO(
                id=user.profile.id,
                user_id=user.profile.user_id,
                full_name=user.profile.full_name,
                display_name=user.profile.display_name,
                avatar_url=user.profile.avatar_url,
                phone_number=user.profile.phone_number,
                university=user.profile.university,
                major=user.profile.major,
                academic_year=user.profile.academic_year,
                created_at=user.profile.created_at,
                updated_at=user.profile.updated_at,
            )

        sub_dto = await self._build_subscription_dto(user)

        full_name = user.profile.full_name if user.profile else user.email
        display_name = user.profile.display_name if user.profile else None
        avatar_url = user.profile.avatar_url if user.profile else None

        return StudentDetailDTO(
            id=user.id,
            email=user.email,
            full_name=full_name,
            display_name=display_name,
            avatar_url=avatar_url,
            is_active=user.is_active,
            is_email_verified=user.is_email_verified,
            current_plan_code=user.current_plan_code,
            roles=[r.name for r in (user.roles or [])],
            created_at=user.created_at,
            updated_at=user.updated_at,
            last_login_at=user.last_login_at,
            profile=profile_dto,
            subscription=sub_dto,
        )

    async def update_student_status(
        self,
        admin_user: UserDTO,
        student_id: uuid.UUID,
        is_active: bool,
        reason: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> StudentDetailDTO:
        """Activate or suspend a student account with session revocation and audit logging.

        Raises:
            AdminActionError: If an admin attempts to suspend their own account.
            AdminUserNotFoundError: If student is not found or not a student.
        """
        # Self-suspension guard
        if student_id == admin_user.id:
            raise AdminActionError("Administrators cannot suspend their own account.")

        user = await self.user_repo.get_by_id(student_id)
        if not user:
            raise AdminUserNotFoundError(f"Student with ID '{student_id}' not found.")

        roles = [r.name.lower() for r in (user.roles or [])]
        if "student" not in roles:
            raise AdminUserNotFoundError(f"User with ID '{student_id}' is not a student.")

        # Update active status
        await self.user_repo.update_user_status(student_id, is_active)

        if not is_active:
            # Revoke all active sessions and invalidate existing access tokens on suspension (P4.8 [H7])
            await self.user_repo.revoke_all_user_sessions(student_id)
            from app.core.auth_cache import set_token_invalid_before

            await set_token_invalid_before(student_id)
            event_type = "account_suspended"
            severity = "warning"
        else:
            from app.core.auth_cache import invalidate_cached_auth_user

            await invalidate_cached_auth_user(student_id, session=getattr(self.user_repo, "session", None))
            event_type = "account_activated"
            severity = "info"

        # Log security audit trail
        await self.audit_repo.log_security_event(
            event_type=event_type,
            actor_user_id=admin_user.id,
            target_user_id=student_id,
            severity=severity,
            ip_address=ip_address,
            user_agent=user_agent,
            details={
                "action": "suspend" if not is_active else "activate",
                "is_active": is_active,
                "reason": reason,
            },
        )

        return await self.get_student_detail(student_id)

    async def override_student_plan(
        self,
        admin_user: UserDTO,
        student_id: uuid.UUID,
        plan_code: str,
        duration_days: int | None = None,
        reason: str = "",
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> StudentDetailDTO:
        """Manually override a student's subscription plan with audit logging.

        Raises:
            AdminActionError: If plan does not exist.
            AdminUserNotFoundError: If student is not found or not a student.
        """
        norm_plan_code = plan_code.strip().lower()
        plan = await self.payment_repo.get_plan_by_code(norm_plan_code)
        if not plan:
            raise AdminActionError(f"Subscription plan '{plan_code}' does not exist.")

        user = await self.user_repo.get_by_id(student_id)
        if not user:
            raise AdminUserNotFoundError(f"Student with ID '{student_id}' not found.")

        roles = [r.name.lower() for r in (user.roles or [])]
        if "student" not in roles:
            raise AdminUserNotFoundError(f"User with ID '{student_id}' is not a student.")

        # Override subscription via payment repository
        await self.payment_repo.override_user_subscription(
            user_id=student_id,
            plan=plan,
            duration_days=duration_days,
        )

        # Log audit trail
        await self.audit_repo.log_security_event(
            event_type="plan_override",
            actor_user_id=admin_user.id,
            target_user_id=student_id,
            severity="info",
            ip_address=ip_address,
            user_agent=user_agent,
            details={
                "plan_code": norm_plan_code,
                "duration_days": duration_days,
                "reason": reason,
            },
        )

        return await self.get_student_detail(student_id)

    async def _build_subscription_dto(self, user: User) -> StudentSubscriptionDTO:
        """Internal helper to construct StudentSubscriptionDTO for a user."""
        active_sub = await self.payment_repo.get_active_subscription(user_id=user.id)
        now = datetime.now(UTC)

        if active_sub:
            ends_at = active_sub.ends_at
            if ends_at is not None and ends_at.tzinfo is None:
                ends_at = ends_at.replace(tzinfo=UTC)

            is_active = active_sub.status == "active" and (ends_at is None or ends_at > now)
            days_remaining = 0
            if is_active and ends_at:
                diff_seconds = (ends_at - now).total_seconds()
                days_remaining = max(1, math.ceil(diff_seconds / 86400.0))

            plan_code = active_sub.plan.code if active_sub.plan else user.current_plan_code
            plan_name = active_sub.plan.name if active_sub.plan else plan_code.capitalize()

            return StudentSubscriptionDTO(
                id=active_sub.id,
                plan_code=plan_code,
                plan_name=plan_name,
                status=active_sub.status,
                starts_at=active_sub.starts_at,
                ends_at=active_sub.ends_at,
                is_active=is_active,
                days_remaining=days_remaining,
            )

        # Free tier fallback
        free_plan = await self.payment_repo.get_plan_by_code(user.current_plan_code)
        plan_name = free_plan.name if free_plan else user.current_plan_code.capitalize()

        return StudentSubscriptionDTO(
            id=None,
            plan_code=user.current_plan_code,
            plan_name=plan_name,
            status="active" if user.current_plan_code == "free" else "inactive",
            starts_at=None,
            ends_at=None,
            is_active=(user.current_plan_code == "free"),
            days_remaining=0,
        )

    async def delete_student(
        self,
        *,
        admin_user: UserDTO | User,
        student_id: uuid.UUID,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> None:
        """Delete a student account (cascade via FKs), forbidding self-deletion and logging audit event."""
        admin_id = admin_user.id
        if admin_id == student_id:
            raise AdminActionError("Administrators cannot delete their own account.")

        target = await self.user_repo.get_by_id(student_id)
        if target is None:
            raise AdminUserNotFoundError(f"User '{student_id}' not found.")

        target_roles = {
            str(getattr(r, "name", "")).strip().lower()
            for r in (getattr(target, "roles", None) or [])
        }
        if "admin" in target_roles or (target_roles and "student" not in target_roles):
            raise AdminForbiddenActionError(
                "Administrators can only delete student accounts; admin accounts cannot be deleted."
            )

        deleted = await self.user_repo.delete_user(student_id)
        if not deleted:
            raise AdminUserNotFoundError(f"User '{student_id}' not found.")

        # Target row was just deleted, so target_user_id must be None to satisfy
        # fk_audit_events_target; deleted_user_id is preserved in details JSONB.
        await self.audit_repo.log_security_event(
            event_type="admin_user_deleted",
            actor_user_id=admin_id,
            target_user_id=None,
            severity="warning",
            ip_address=ip_address,
            user_agent=user_agent,
            details={
                "deleted_user_id": str(student_id),
                "deleted_email": target.email,
            },
        )
        from app.core.auth_cache import invalidate_cached_auth_user

        await invalidate_cached_auth_user(student_id, session=getattr(self.user_repo, "session", None))


def get_admin_user_service(
    user_repo: Annotated[UserRepository, Depends(get_user_repo)],
    audit_repo: Annotated[AuditRepository, Depends(get_audit_repo)],
    payment_repo: Annotated[PaymentRepository, Depends(get_payment_repo)],
) -> AdminUserService:
    """FastAPI dependency provider for AdminUserService."""
    return AdminUserService(
        user_repo=user_repo,
        audit_repo=audit_repo,
        payment_repo=payment_repo,
    )


class AdminAIService:
    """Service handling administrator AI usage analytics and quota policy management (US 2.23)."""

    def __init__(
        self,
        quota_repo: QuotaPolicyRepository,
        ai_usage_repo: AIUsageRepository,
        audit_repo: AuditRepository,
        quota_service: AIQuotaService | None = None,
    ) -> None:
        self.quota_repo = quota_repo
        self.ai_usage_repo = ai_usage_repo
        self.audit_repo = audit_repo
        self.quota_service = quota_service

    async def get_quota_policies(self) -> list[QuotaPolicyDTO]:
        """Fetch all subscription plan quota policies with joined plan and updater info."""
        policies = await self.quota_repo.get_all_policies()
        dtos: list[QuotaPolicyDTO] = []
        for p in policies:
            plan_code = p.plan.code if p.plan else "unknown"
            plan_name = p.plan.name if p.plan else plan_code.capitalize()
            updater_email = p.updater.email if p.updater else None

            dtos.append(
                QuotaPolicyDTO(
                    id=p.id,
                    plan_id=p.plan_id,
                    plan_code=plan_code,
                    plan_name=plan_name,
                    request_limit_per_day=p.request_limit_per_day,
                    token_limit_per_day=p.token_limit_per_day,
                    warning_threshold_percent=p.warning_threshold_percent,
                    updated_by=p.updated_by,
                    updater_email=updater_email,
                    created_at=p.created_at,
                    updated_at=p.updated_at,
                )
            )
        return dtos

    async def update_quota_policy(
        self,
        plan_code: str,
        request_limit_per_day: int,
        token_limit_per_day: int | None,
        warning_threshold_percent: int,
        admin_user: UserDTO | User,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> QuotaPolicyDTO:
        """Update quota policy for a subscription plan tier, log audit event, and update cache."""
        norm_code = plan_code.strip().lower()

        if request_limit_per_day < 0:
            raise AdminActionError("request_limit_per_day must be non-negative (>= 0).")
        if token_limit_per_day is not None and token_limit_per_day < 0:
            raise AdminActionError("token_limit_per_day must be non-negative (>= 0) or None.")
        if not (1 <= warning_threshold_percent <= 100):
            raise AdminActionError("warning_threshold_percent must be between 1 and 100.")

        try:
            updated_policy = await self.quota_repo.update_policy(
                plan_code=norm_code,
                request_limit_per_day=request_limit_per_day,
                token_limit_per_day=token_limit_per_day,
                warning_threshold_percent=warning_threshold_percent,
                updated_by=admin_user.id,
            )
        except QuotaPolicyNotFoundError as exc:
            raise AdminActionError(str(exc)) from exc

        # Update in-memory defaults on AIQuotaService and invalidate Redis policy cache
        if self.quota_service:
            if norm_code == "free":
                self.quota_service.update_limits(
                    free_limit=request_limit_per_day,
                    warning_threshold_percent=float(warning_threshold_percent),
                )
            elif norm_code == "pro":
                self.quota_service.update_limits(
                    pro_limit=request_limit_per_day,
                    warning_threshold_percent=float(warning_threshold_percent),
                )
        from app.services.plan_entitlements import invalidate_quota_policy_cache

        await invalidate_quota_policy_cache(norm_code)

        # Log security audit event (US 2.23 / Invariant 6)
        await self.audit_repo.log_security_event(
            event_type="quota_policy_updated",
            actor_user_id=admin_user.id,
            severity="info",
            ip_address=ip_address,
            user_agent=user_agent,
            details={
                "plan_code": norm_code,
                "request_limit_per_day": request_limit_per_day,
                "token_limit_per_day": token_limit_per_day,
                "warning_threshold_percent": warning_threshold_percent,
            },
        )

        plan_code_val = updated_policy.plan.code if updated_policy.plan else norm_code
        plan_name_val = updated_policy.plan.name if updated_policy.plan else norm_code.capitalize()
        updater_email = updated_policy.updater.email if updated_policy.updater else None

        return QuotaPolicyDTO(
            id=updated_policy.id,
            plan_id=updated_policy.plan_id,
            plan_code=plan_code_val,
            plan_name=plan_name_val,
            request_limit_per_day=updated_policy.request_limit_per_day,
            token_limit_per_day=updated_policy.token_limit_per_day,
            warning_threshold_percent=updated_policy.warning_threshold_percent,
            updated_by=updated_policy.updated_by,
            updater_email=updater_email,
            created_at=updated_policy.created_at,
            updated_at=updated_policy.updated_at,
        )

    async def get_ai_analytics(self, days: int = 30) -> SystemAnalyticsResult:
        """Fetch system-wide aggregated AI metrics and breakdowns."""
        if days < 1 or days > 365:
            raise AdminActionError("days must be between 1 and 365.")
        now = datetime.now(UTC)
        start_time = now - timedelta(days=days)
        return await self.ai_usage_repo.get_system_analytics(
            start_time=start_time,
            end_time=now,
        )

    async def get_top_ai_consumers(
        self,
        limit: int = 10,
        days: int = 30,
    ) -> list[TopAIUserDTO]:
        """Fetch top AI token consumers over the specified time window."""
        clamped_limit = max(1, min(limit, 100))
        if days < 1 or days > 365:
            raise AdminActionError("days must be between 1 and 365.")
        start_time = datetime.now(UTC) - timedelta(days=days)
        items = await self.ai_usage_repo.get_top_users(
            limit=clamped_limit,
            start_time=start_time,
        )
        return [
            TopAIUserDTO(
                user_id=item.user_id,
                email=item.email,
                full_name=item.full_name,
                total_requests=item.total_requests,
                prompt_tokens=item.prompt_tokens,
                completion_tokens=item.completion_tokens,
                total_tokens=item.total_tokens,
                estimated_cost=item.estimated_cost,
            )
            for item in items
        ]

    async def get_telemetry_logs(
        self,
        page: int = 1,
        page_size: int = 50,
        feature: str | None = None,
        request_status: str | None = None,
        user_id: uuid.UUID | None = None,
    ) -> PaginatedTelemetryLogsDTO:
        """Fetch paginated AI telemetry logs with filters."""
        clamped_page = max(1, page)
        clamped_page_size = max(1, min(page_size, 100))
        skip = (clamped_page - 1) * clamped_page_size

        logs, total_count = await self.ai_usage_repo.get_telemetry_logs(
            limit=clamped_page_size,
            skip=skip,
            feature=feature,
            request_status=request_status,
            user_id=user_id,
        )

        total_pages = math.ceil(total_count / clamped_page_size) if total_count > 0 else 0

        dtos = [
            TelemetryLogItemDTO(
                id=log.id,
                user_id=log.user_id,
                conversation_id=log.conversation_id,
                message_id=log.message_id,
                feature=log.feature,
                provider=log.provider,
                model_name=log.model_name,
                prompt_tokens=log.prompt_tokens,
                completion_tokens=log.completion_tokens,
                total_tokens=log.total_tokens,
                estimated_cost=float(log.estimated_cost),
                latency_ms=log.latency_ms,
                request_status=log.request_status,
                error_message=log.error_message,
                created_at=log.created_at,
            )
            for log in logs
        ]

        return PaginatedTelemetryLogsDTO(
            items=dtos,
            total_count=total_count,
            page=clamped_page,
            page_size=clamped_page_size,
            total_pages=total_pages,
        )


def get_admin_ai_service(
    quota_repo: Annotated[QuotaPolicyRepository, Depends(get_quota_repo)],
    ai_usage_repo: Annotated[AIUsageRepository, Depends(get_ai_usage_repo)],
    audit_repo: Annotated[AuditRepository, Depends(get_audit_repo)],
    quota_service: Annotated[AIQuotaService, Depends(get_quota_service)],
) -> AdminAIService:
    """FastAPI dependency provider for AdminAIService."""
    return AdminAIService(
        quota_repo=quota_repo,
        ai_usage_repo=ai_usage_repo,
        audit_repo=audit_repo,
        quota_service=quota_service,
    )


# ---------------------------------------------------------------------------
# Admin System Resource & Storage DTOs and Service (US 2.24 / TASK-M6-06)
# ---------------------------------------------------------------------------


@dataclass
class StorageMimeTypeDTO:
    """MIME type breakdown item for document storage."""

    mime_type: str
    count: int
    total_bytes: int


@dataclass
class StorageStatusDTO:
    """Status breakdown item for documents."""

    status: str
    count: int


@dataclass
class StorageReportDTO:
    """Aggregated document and vector storage telemetry report."""

    total_documents: int
    total_bytes: int
    average_bytes: float
    total_chunks: int
    embedded_chunks: int
    by_mime_type: list[StorageMimeTypeDTO]
    by_status: list[StorageStatusDTO]


@dataclass
class TopStorageUserDTO:
    """Top student storage consumer ranked by byte volume."""

    user_id: uuid.UUID
    email: str
    full_name: str
    document_count: int
    total_bytes: int


@dataclass
class JobTaskTypeDTO:
    """Task type breakdown item for background jobs."""

    task_type: str
    count: int


@dataclass
class JobStatusDTO:
    """Status breakdown item for background jobs."""

    status: str
    count: int


@dataclass
class JobsReportDTO:
    """Aggregated background Celery job telemetry report."""

    days: int
    total_jobs: int
    completed_jobs: int
    failed_jobs: int
    running_jobs: int
    queued_jobs: int
    cancelled_jobs: int
    failure_rate: float
    worker_status: str
    by_task_type: list[JobTaskTypeDTO]
    by_status: list[JobStatusDTO]


@dataclass
class SystemOverviewDTO:
    """Unified system dashboard summary."""

    total_users: int
    active_users: int
    total_documents: int
    total_bytes: int
    total_chunks: int
    embedded_chunks: int
    total_ai_requests: int
    total_jobs: int


class AdminSystemService:
    """Service handling system-wide storage, background job telemetry, and resource consumption reports (US 2.24)."""

    def __init__(
        self,
        document_repo: DocumentRepository,
        chunk_repo: DocumentChunkRepository,
        job_repo: JobRepository,
        user_repo: UserRepository,
        ai_usage_repo: AIUsageRepository | None = None,
        payment_repo: PaymentRepository | None = None,
    ) -> None:
        self.document_repo = document_repo
        self.chunk_repo = chunk_repo
        self.job_repo = job_repo
        self.user_repo = user_repo
        self.ai_usage_repo = ai_usage_repo
        self.payment_repo = payment_repo

    async def get_storage_report(self) -> StorageReportDTO:
        """Fetch system-wide document storage and vector chunk metrics."""
        storage_stats = await self.document_repo.get_system_storage_stats()
        chunk_stats = await self.chunk_repo.get_system_chunk_stats()

        return StorageReportDTO(
            total_documents=storage_stats["total_documents"],
            total_bytes=storage_stats["total_bytes"],
            average_bytes=storage_stats["average_bytes"],
            total_chunks=chunk_stats["total_chunks"],
            embedded_chunks=chunk_stats["embedded_chunks"],
            by_mime_type=[
                StorageMimeTypeDTO(**item) for item in storage_stats["by_mime_type"]
            ],
            by_status=[
                StorageStatusDTO(**item) for item in storage_stats["by_status"]
            ],
        )

    async def get_top_storage_users(self, limit: int = 10) -> list[TopStorageUserDTO]:
        """Fetch ranked list of students consuming the highest storage volume."""
        clamped_limit = max(1, min(limit, 100))
        users = await self.document_repo.get_top_storage_users(limit=clamped_limit)
        return [TopStorageUserDTO(**u) for u in users]

    async def get_jobs_report(self, days: int = 30) -> JobsReportDTO:
        """Fetch background Celery job execution stats and worker health."""
        if days < 1 or days > 365:
            raise AdminActionError("days must be between 1 and 365.")
        job_stats = await self.job_repo.get_system_job_stats(days=days)

        failure_rate = job_stats["failure_rate"]
        total_jobs = job_stats["total_jobs"]
        if total_jobs == 0:
            worker_status = "idle"
        elif failure_rate >= 50.0:
            worker_status = "critical"
        elif failure_rate >= 15.0:
            worker_status = "degraded"
        else:
            worker_status = "healthy"

        return JobsReportDTO(
            days=job_stats["days"],
            total_jobs=job_stats["total_jobs"],
            completed_jobs=job_stats["completed_jobs"],
            failed_jobs=job_stats["failed_jobs"],
            running_jobs=job_stats["running_jobs"],
            queued_jobs=job_stats["queued_jobs"],
            cancelled_jobs=job_stats.get("cancelled_jobs", 0),
            failure_rate=failure_rate,
            worker_status=worker_status,
            by_task_type=[JobTaskTypeDTO(**item) for item in job_stats["by_task_type"]],
            by_status=[JobStatusDTO(**item) for item in job_stats["by_status"]],
        )

    async def get_system_overview(self) -> SystemOverviewDTO:
        """Fetch unified system overview metrics combining users, storage, vectors, AI, and jobs."""
        if isinstance(self.user_repo, UserRepository):
            total_users, active_users = await self.user_repo.get_user_counts()
        else:
            total_users = await self.user_repo.get_total_users_count()
            active_users = await self.user_repo.get_active_users_count()

        if isinstance(self.document_repo, DocumentRepository):
            storage_stats = await self.document_repo.get_system_storage_totals()
        else:
            storage_stats = await self.document_repo.get_system_storage_stats()

        chunk_stats = await self.chunk_repo.get_system_chunk_stats()
        total_jobs = await self.job_repo.get_total_jobs_count()
        total_ai_requests = 0
        if self.ai_usage_repo is not None:
            total_ai_requests = await self.ai_usage_repo.get_total_requests_count()

        return SystemOverviewDTO(
            total_users=total_users,
            active_users=active_users,
            total_documents=storage_stats["total_documents"],
            total_bytes=storage_stats["total_bytes"],
            total_chunks=chunk_stats["total_chunks"],
            embedded_chunks=chunk_stats["embedded_chunks"],
            total_ai_requests=total_ai_requests,
            total_jobs=total_jobs,
        )

    async def retry_failed_job(self, job_id: uuid.UUID) -> dict[str, Any]:
        """Reset a failed BackgroundJob to queued and re-dispatch via TaskQueueClient."""
        job = await self.job_repo.get_job_by_id(job_id) if hasattr(self.job_repo, "get_job_by_id") else None
        if job is None:
            raise AdminActionError(f"Background job '{job_id}' not found.")
        if job.status not in ("failed", "cancelled"):
            raise AdminActionError(
                f"Background job '{job_id}' is in status '{job.status}' and cannot be retried."
            )

        updated = await self.job_repo.update_job_status(
            job_id=job.id,
            status="queued",
            progress_percent=0,
            error_message=None,
        )
        if updated is None:
            raise AdminActionError(f"Failed to reset job '{job_id}'.")

        from app.clients.queue_client import get_queue_client
        from app.worker.idempotency import get_idempotency_guard

        queue_client = get_queue_client()
        idempotency_task_names = {
            "document_summarization": "document_summarization",
            "question_generation": "question.generate_bank",
            "study_plan_generation": "study_plan_generation",
        }
        idem_name = idempotency_task_names.get(str(job.job_type))
        if idem_name:
            try:
                get_idempotency_guard().release(str(job.id), task_name=idem_name)
            except Exception as lock_exc:
                logger.warning("Failed to release idempotency lock for job %s: %s", job.id, lock_exc)

        raw_result = getattr(job, "result", None)
        retry_payload = (
            raw_result.get("_retry_payload")
            if isinstance(raw_result, dict) and isinstance(raw_result.get("_retry_payload"), dict)
            else None
        )

        celery_task_id = ""
        try:
            job_type = str(job.job_type)
            user_id_str = str(job.user_id) if job.user_id else ""
            if job_type == "document_summarization" and retry_payload and retry_payload.get("document_id"):
                celery_task_id = queue_client.dispatch_task(
                    "app.worker.tasks.summary.generate_summary",
                    kwargs={
                        "job_id": str(job.id),
                        "document_id": str(retry_payload["document_id"]),
                        "user_id": user_id_str,
                        "summary_type": str(retry_payload.get("summary_type", "general")),
                        "plan_code": str(retry_payload.get("plan_code", "free")),
                        "summary_scope_mode": str(
                            retry_payload.get("summary_scope_mode", "document_outline")
                        ),
                        "chapter_id": retry_payload.get("chapter_id"),
                        "chapter_ids": retry_payload.get("chapter_ids"),
                    },
                    queue="summaries",
                )
            elif job_type == "question_generation" and retry_payload and isinstance(retry_payload.get("payload"), dict):
                celery_task_id = queue_client.enqueue_question_bank_generation(
                    job_id=str(job.id),
                    user_id=user_id_str,
                    payload=retry_payload["payload"],
                )
            elif (
                job_type == "study_plan_generation"
                and retry_payload
                and retry_payload.get("start_date_str")
                and retry_payload.get("end_date_str")
            ):
                celery_task_id = queue_client.enqueue_study_plan_generation(
                    job_id=str(job.id),
                    user_id=user_id_str,
                    payload={
                        "name": retry_payload.get("name"),
                        "start_date_str": str(retry_payload["start_date_str"]),
                        "end_date_str": str(retry_payload["end_date_str"]),
                        "target_goals": retry_payload.get("target_goals"),
                        "plan_code": str(retry_payload.get("plan_code", "free")),
                    },
                )
            elif job_type not in idempotency_task_names:
                celery_task_id = queue_client.dispatch_task(
                    "app.worker.tasks.document_tasks.scan_stuck_document_tasks",
                    kwargs={"limit": 50},
                    queue="documents",
                )
            else:
                logger.warning(
                    "Admin retry for job %s (type=%s) skipped Celery dispatch: missing stored _retry_payload.",
                    job.id,
                    job_type,
                )
        except Exception as exc:
            logger.warning("Failed to dispatch retried job %s: %s", job.id, exc)
            celery_task_id = ""

        return {
            "job_id": str(job.id),
            "job_type": job.job_type,
            "status": "queued",
            "celery_task_id": celery_task_id,
        }

    async def get_payments_report(self, days: int = 30) -> dict[str, Any]:
        """Return SePay revenue and webhook reconciliation metrics for Admin dashboard."""
        if days < 1 or days > 365:
            raise AdminActionError("days must be between 1 and 365.")
        if self.payment_repo is None:
            return {
                "days": days,
                "total_revenue_vnd": 0,
                "total_transactions": 0,
                "completed_transactions": 0,
                "pending_transactions": 0,
                "needs_review_transactions": 0,
                "failed_transactions": 0,
                "refunded_transactions": 0,
                "by_status": {},
                "webhook_by_status": {},
            }
        return await self.payment_repo.get_admin_payment_reconciliation_stats(days=days)


def get_admin_system_service(
    document_repo: Annotated[DocumentRepository, Depends(get_document_repo)],
    chunk_repo: Annotated[DocumentChunkRepository, Depends(get_chunk_repo)],
    job_repo: Annotated[JobRepository, Depends(get_job_repo)],
    user_repo: Annotated[UserRepository, Depends(get_user_repo)],
    ai_usage_repo: Annotated[AIUsageRepository, Depends(get_ai_usage_repo)],
    payment_repo: Annotated[PaymentRepository, Depends(get_payment_repo)],
) -> AdminSystemService:
    """FastAPI dependency provider for AdminSystemService."""
    return AdminSystemService(
        document_repo=document_repo,
        chunk_repo=chunk_repo,
        job_repo=job_repo,
        user_repo=user_repo,
        ai_usage_repo=ai_usage_repo,
        payment_repo=payment_repo,
    )

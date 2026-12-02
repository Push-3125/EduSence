"""Academic Progress Service and DTOs (TASK-M5-07 / US 2.17, 2.18).

Adheres strictly to:
- Invariant 2: Layered architecture (Routers -> Services -> Repositories).
- Invariant 6: Strict tenant isolation (all operations scoped to authenticated user_id).
- Business Rules:
  1. Blended progress percentage from study plan items and practice exercises.
  2. Risk status evaluation:
     - 'at_risk': progress_percent < 50% and exam within 7 days.
     - 'on_track': default healthy status.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import Depends

from app.repositories.course_repo import Course, CourseRepository, get_course_repo
from app.repositories.exam_repo import Exam, ExamRepository, get_exam_repo
from app.repositories.notification_repo import NotificationRepository, get_notification_repo
from app.repositories.progress_repo import (
    ProgressRepository,
    get_progress_repo,
)
from app.repositories.question_repo import QuestionRepository, get_question_repo
from app.repositories.study_plan_repo import (
    StudyPlanRepository,
    get_study_plan_repo,
)


class ProgressServiceError(Exception):
    """Base exception for progress service errors."""


class CourseNotFoundError(ProgressServiceError):
    """Raised when a course is not found or does not belong to the authenticated user."""


@dataclass
class CourseProgressDTO:
    """Decoupled DTO representing progress for an individual course."""

    course_id: uuid.UUID
    course_name: str
    course_code: str
    study_items_total: int
    study_items_completed: int
    progress_percent: float
    risk_status: str
    last_calculated_at: datetime


@dataclass
class DashboardProgressDTO:
    """Decoupled DTO representing aggregated academic dashboard metrics."""

    total_courses: int
    overall_progress_percent: float
    on_track_count: int
    at_risk_count: int
    overdue_count: int
    courses: list[CourseProgressDTO]
    upcoming_urgent_deadlines: int


class ProgressService:
    """Service encapsulating course progress calculation, risk assessment, and dashboard analytics."""

    def __init__(
        self,
        progress_repo: ProgressRepository,
        course_repo: CourseRepository,
        study_plan_repo: StudyPlanRepository,
        exam_repo: ExamRepository,
        question_repo: QuestionRepository | None = None,
        notification_repo: NotificationRepository | None = None,
    ) -> None:
        self.progress_repo = progress_repo
        self.course_repo = course_repo
        self.study_plan_repo = study_plan_repo
        self.exam_repo = exam_repo
        self.question_repo = question_repo
        self.notification_repo = notification_repo

    async def _maybe_notify_progress_event(
        self,
        *,
        user_id: uuid.UUID,
        course: Course,
        progress_percent: float,
        risk_status: str,
        now: datetime,
    ) -> None:
        """Emit deduplicated weekly progress alert on at_risk warning or 100% completion."""
        if self.notification_repo is None:
            return
        iso_year, iso_week, _ = now.isocalendar()
        week_tag = f"{iso_year}-W{iso_week:02d}"
        if risk_status == "at_risk":
            dedup_key = f"progress_at_risk:{user_id}:{course.id}:{week_tag}"
            notif_type = "progress_at_risk"
            title = f"Cảnh báo tiến độ: {course.name}"
            content = (
                f"Môn {course.name} đang ở mức {progress_percent:.0f}% "
                f"và sắp có kỳ thi trong 7 ngày tới."
            )
        elif progress_percent >= 100.0:
            dedup_key = f"progress_completed:{user_id}:{course.id}:{week_tag}"
            notif_type = "progress_goal_completed"
            title = f"Hoàn thành mục tiêu: {course.name}"
            content = f"Chúc mừng! Bạn đã hoàn thành 100% kế hoạch học tập cho môn {course.name}."
        else:
            return

        try:
            exists = await self.notification_repo.exists_by_dedup_key(
                user_id=user_id,
                channel="in_app",
                deduplication_key=dedup_key,
            )
            if exists:
                return
            await self.notification_repo.create(
                user_id=user_id,
                notification_type=notif_type,
                category="progress",
                title=title[:255],
                content=content,
                channel="in_app",
                deduplication_key=dedup_key,
                target_url=f"/courses/{course.id}",
                sent_at=now,
                status="sent",
            )
        except Exception:
            return

    @staticmethod
    def _evaluate_course_metrics(
        user_id: uuid.UUID,
        course: Course,
        study_counts: tuple[int, int],
        exams: list[Exam],
        now: datetime,
        seven_days_later: datetime,
        practice_counts: tuple[int, int] = (0, 0),
    ) -> dict[str, Any]:
        """Compute blended completion percentage and risk classification for a course."""
        study_items_total, study_items_completed = study_counts
        practice_total, practice_completed = practice_counts

        total_tasks = study_items_total + practice_total
        completed_tasks = study_items_completed + practice_completed
        if total_tasks > 0:
            raw_percent = (completed_tasks / total_tasks) * 100.0
            progress_percent = round(min(100.0, max(0.0, raw_percent)), 2)
        else:
            progress_percent = 0.0

        has_exam_within_7_days = any(
            now
            <= (e.exam_at if e.exam_at.tzinfo else e.exam_at.replace(tzinfo=UTC))
            <= seven_days_later
            for e in exams
        )

        if progress_percent < 50.0 and has_exam_within_7_days:
            risk_status = "at_risk"
        else:
            risk_status = "on_track"

        return {
            "user_id": user_id,
            "course_id": course.id,
            "study_items_total": study_items_total,
            "study_items_completed": study_items_completed,
            "progress_percent": progress_percent,
            "risk_status": risk_status,
        }

    async def calculate_course_progress(
        self, user_id: uuid.UUID, course_id: uuid.UUID
    ) -> CourseProgressDTO:
        """Calculate and persist progress for a single course owned by user."""
        course = await self.course_repo.get_by_id_and_user(
            course_id=course_id, user_id=user_id
        )
        if not course:
            raise CourseNotFoundError(f"Course '{course_id}' was not found.")

        now = datetime.now(UTC)
        seven_days_later = now + timedelta(days=7)

        study_counts_map = await self.study_plan_repo.get_item_counts_by_courses(
            user_id=user_id, course_ids=[course_id]
        )
        exams_map = await self.exam_repo.list_upcoming_by_courses(
            user_id=user_id, course_ids=[course_id], from_dt=now
        )
        practice_counts_map: dict[uuid.UUID, tuple[int, int]] = {}
        if self.question_repo is not None and hasattr(
            self.question_repo, "get_practice_completion_by_courses"
        ):
            practice_counts_map = await self.question_repo.get_practice_completion_by_courses(
                user_id=user_id, course_ids=[course_id]
            )

        metrics = self._evaluate_course_metrics(
            user_id=user_id,
            course=course,
            study_counts=study_counts_map.get(course_id, (0, 0)),
            exams=exams_map.get(course_id, []),
            now=now,
            seven_days_later=seven_days_later,
            practice_counts=practice_counts_map.get(course_id, (0, 0)),
        )

        progress = await self.progress_repo.upsert_course_progress(**metrics)
        await self._maybe_notify_progress_event(
            user_id=user_id,
            course=course,
            progress_percent=float(progress.progress_percent),
            risk_status=progress.risk_status,
            now=now,
        )

        return CourseProgressDTO(
            course_id=course.id,
            course_name=course.name,
            course_code=course.course_code or "",
            study_items_total=progress.study_items_total,
            study_items_completed=progress.study_items_completed,
            progress_percent=float(progress.progress_percent),
            risk_status=progress.risk_status,
            last_calculated_at=progress.last_calculated_at,
        )

    async def _recalculate_all_with_context(
        self,
        user_id: uuid.UUID,
    ) -> tuple[
        list[CourseProgressDTO],
        dict[uuid.UUID, list[Exam]],
        datetime,
        datetime,
    ]:
        """Batch-recalculate progress for all active courses in constant SQL queries."""
        now = datetime.now(UTC)
        seven_days_later = now + timedelta(days=7)

        courses = await self.course_repo.list_all_by_user(
            user_id=user_id, status="active", limit=100
        )
        if not courses:
            return [], {}, now, seven_days_later

        course_ids = [course.id for course in courses]
        study_counts_by_course = await self.study_plan_repo.get_item_counts_by_courses(
            user_id=user_id, course_ids=course_ids
        )
        exams_by_course = await self.exam_repo.list_upcoming_by_courses(
            user_id=user_id, course_ids=course_ids, from_dt=now
        )
        practice_counts_by_course: dict[uuid.UUID, tuple[int, int]] = {}
        if self.question_repo is not None and hasattr(
            self.question_repo, "get_practice_completion_by_courses"
        ):
            practice_counts_by_course = (
                await self.question_repo.get_practice_completion_by_courses(
                    user_id=user_id, course_ids=course_ids
                )
            )

        upsert_rows = [
            self._evaluate_course_metrics(
                user_id=user_id,
                course=course,
                study_counts=study_counts_by_course.get(course.id, (0, 0)),
                exams=exams_by_course.get(course.id, []),
                now=now,
                seven_days_later=seven_days_later,
                practice_counts=practice_counts_by_course.get(course.id, (0, 0)),
            )
            for course in courses
        ]
        progress_by_course = await self.progress_repo.bulk_upsert_course_progress(
            upsert_rows
        )

        results = [
            CourseProgressDTO(
                course_id=course.id,
                course_name=course.name,
                course_code=course.course_code or "",
                study_items_total=progress_by_course[course.id].study_items_total,
                study_items_completed=progress_by_course[course.id].study_items_completed,
                progress_percent=float(progress_by_course[course.id].progress_percent),
                risk_status=progress_by_course[course.id].risk_status,
                last_calculated_at=progress_by_course[course.id].last_calculated_at,
            )
            for course in courses
        ]
        return results, exams_by_course, now, seven_days_later

    async def recalculate_all_progress(
        self, user_id: uuid.UUID
    ) -> list[CourseProgressDTO]:
        """Recalculate and persist progress for all active courses owned by user."""
        results, _, _, _ = await self._recalculate_all_with_context(user_id=user_id)
        return results

    async def get_course_progress(
        self, user_id: uuid.UUID, course_id: uuid.UUID
    ) -> CourseProgressDTO:
        """Fetch updated progress for a specific course verifying ownership."""
        return await self.calculate_course_progress(user_id=user_id, course_id=course_id)

    async def list_course_progress(
        self, user_id: uuid.UUID
    ) -> list[CourseProgressDTO]:
        """List progress for all student courses."""
        return await self.recalculate_all_progress(user_id=user_id)

    async def get_dashboard(self, user_id: uuid.UUID) -> DashboardProgressDTO:
        """Get full aggregated academic progress dashboard for authenticated student."""
        (
            courses_progress,
            exams_by_course,
            now,
            seven_days_later,
        ) = await self._recalculate_all_with_context(user_id=user_id)
        total_courses = len(courses_progress)

        if total_courses > 0:
            overall_progress_percent = round(
                sum(c.progress_percent for c in courses_progress) / total_courses, 2
            )
        else:
            overall_progress_percent = 0.0

        on_track_count = sum(1 for c in courses_progress if c.risk_status == "on_track")
        at_risk_count = sum(1 for c in courses_progress if c.risk_status == "at_risk")
        overdue_count = sum(1 for c in courses_progress if c.risk_status == "overdue")

        urgent_exams = 0
        for course_exams in exams_by_course.values():
            for e in course_exams:
                exam_at_utc = (
                    e.exam_at if e.exam_at.tzinfo else e.exam_at.replace(tzinfo=UTC)
                )
                if now <= exam_at_utc <= seven_days_later:
                    urgent_exams += 1

        return DashboardProgressDTO(
            total_courses=total_courses,
            overall_progress_percent=overall_progress_percent,
            on_track_count=on_track_count,
            at_risk_count=at_risk_count,
            overdue_count=overdue_count,
            courses=courses_progress,
            upcoming_urgent_deadlines=urgent_exams,
        )


def get_progress_service(
    progress_repo: Annotated[ProgressRepository, Depends(get_progress_repo)],
    course_repo: Annotated[CourseRepository, Depends(get_course_repo)],
    study_plan_repo: Annotated[StudyPlanRepository, Depends(get_study_plan_repo)],
    exam_repo: Annotated[ExamRepository, Depends(get_exam_repo)],
    question_repo: Annotated[QuestionRepository, Depends(get_question_repo)],
    notification_repo: Annotated[NotificationRepository, Depends(get_notification_repo)],
) -> ProgressService:
    """FastAPI dependency provider for ProgressService."""
    return ProgressService(
        progress_repo=progress_repo,
        course_repo=course_repo,
        study_plan_repo=study_plan_repo,
        exam_repo=exam_repo,
        question_repo=question_repo,
        notification_repo=notification_repo,
    )


__all__ = [
    "CourseNotFoundError",
    "CourseProgressDTO",
    "DashboardProgressDTO",
    "ProgressService",
    "ProgressServiceError",
    "get_progress_service",
]

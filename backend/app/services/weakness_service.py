"""Weakness Analysis, Remediation Plan (70/30) & Study Plan Boost Service (YC 9).

Implements:
- Per-attempt exponential recency decay (0.85**rank) with 1.25x weight on final exams (Audit #35).
- Hysteresis rules: weak when weighted_score < 60% AND questions >= min_questions;
  recovers ONLY when reaching >= 75% with sufficient questions (Audit #9 & #35).
- Priority ranking (lowest score + CLO priority) with direct links to chapter summary & 70/30 practice.
- Automatic Study Plan boosting to the very top of the user's active plan (Audit #34).
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import Depends

from app.core.config import settings
from app.repositories.study_plan_repo import StudyPlanRepository, get_study_plan_repo
from app.repositories.weakness_repo import WeaknessRepository, get_weakness_repo

logger = logging.getLogger(__name__)

RECENCY_DECAY_FACTOR = 0.85
FINAL_EXAM_WEIGHT_MULTIPLIER = 1.25
OPEN_STUDY_ITEM_STATUSES = frozenset({"pending", "accepted", "in_progress"})


class WeaknessCourseNotFoundError(Exception):
    """Raised when the target course does not exist or is not owned by user."""


@dataclass(slots=True)
class WeaknessProfileDTO:
    """Single chapter or CLO weakness metric snapshot."""

    course_id: uuid.UUID
    target_type: str  # "chapter" | "clo"
    chapter_id: uuid.UUID | None
    clo_id: uuid.UUID | None
    topic_name: str
    weighted_score: float  # 0.0 - 1.0
    weighted_score_pct: float  # 0.0 - 100.0
    questions_answered: int
    is_weak: bool
    priority_rank: int | None
    last_attempt_at: datetime | None
    summary_url: str
    practice_url: str


@dataclass(slots=True)
class CourseWeaknessAnalysisDTO:
    """Aggregated weakness report & 70/30 remediation recommendations for a course."""

    course_id: uuid.UUID
    course_name: str
    weak_chapters: list[WeaknessProfileDTO] = field(default_factory=list)
    weak_clos: list[WeaknessProfileDTO] = field(default_factory=list)
    all_profiles: list[WeaknessProfileDTO] = field(default_factory=list)
    recommended_practice_url: str | None = None
    remediation_summary: str | None = None


@dataclass(slots=True)
class StudyPlanBoostResultDTO:
    """Outcome of pushing weak items to the top of the user's active Study Plan."""

    study_plan_id: uuid.UUID | None
    items_added: int
    added_titles: list[str] = field(default_factory=list)


def _compute_weighted_score_over_attempts(
    attempts: list[dict[str, Any]],
) -> float:
    """Compute per-attempt recency-weighted score (Audit #35: equal weight within same attempt)."""
    if not attempts:
        return 0.0
    weighted_sum = 0.0
    total_weight = 0.0
    # attempts are ordered oldest -> newest, so newest has rank 0
    total_attempts = len(attempts)
    for idx, att in enumerate(attempts):
        rank_from_newest = (total_attempts - 1) - idx
        base_weight = RECENCY_DECAY_FACTOR ** rank_from_newest
        if att.get("preset_type") == "final":
            base_weight *= FINAL_EXAM_WEIGHT_MULTIPLIER
        q_ratios: list[float] = att["ratios"]
        for ratio in q_ratios:
            weighted_sum += ratio * base_weight
            total_weight += base_weight
    if total_weight <= 0:
        return 0.0
    return max(0.0, min(1.0, weighted_sum / total_weight))


def evaluate_scope_attempts(
    attempt_records: list[dict[str, Any]],
    *,
    score_threshold: float | None = None,
    recovery_threshold: float | None = None,
    min_questions: int | None = None,
) -> tuple[float, int, bool, datetime | None]:
    """Evaluate a scope's chronological attempt history with per-attempt decay & hysteresis.

    Args:
        attempt_records: Chronological (oldest -> newest) list of dicts:
            {"attempt_id": UUID, "graded_at": datetime, "preset_type": str|None, "ratios": list[float]}.
        score_threshold: Below this -> weak (default settings.weakness_score_threshold = 0.60).
        recovery_threshold: At or above this -> recover from weak (default 0.75).
        min_questions: Minimum answered questions required to flag weak or recover via latest attempt (default 3).

    Returns:
        Tuple of (weighted_score, total_questions_answered, is_weak, last_attempt_at).
    """
    weak_thresh = (
        float(score_threshold)
        if score_threshold is not None
        else float(settings.weakness_score_threshold)
    )
    recover_thresh = (
        float(recovery_threshold)
        if recovery_threshold is not None
        else float(settings.weakness_recovery_threshold)
    )
    min_q = (
        int(min_questions)
        if min_questions is not None
        else int(settings.weakness_min_questions)
    )

    if not attempt_records:
        return 0.0, 0, False, None

    is_weak = False
    running_questions = 0
    running_score = 0.0
    last_attempt_at: datetime | None = None

    for idx, att in enumerate(attempt_records):
        ratios = att["ratios"]
        if not ratios:
            continue
        running_questions += len(ratios)
        last_attempt_at = att.get("graded_at") or last_attempt_at
        prefix = attempt_records[: idx + 1]
        running_score = _compute_weighted_score_over_attempts(prefix)
        att_avg = sum(ratios) / len(ratios)

        if not is_weak:
            if running_questions >= min_q and running_score < weak_thresh:
                is_weak = True
        else:
            # Hysteresis recovery (YC 9 / Audit #9 & #35):
            # 1) Full weighted average reaches >= 75%, OR
            # 2) Latest attempt itself has >= min_q questions and scores >= 75%
            # (prevents 1 lucky question from erasing weakness while allowing real mastery to recover)
            if running_score >= recover_thresh or (
                len(ratios) >= min_q and att_avg >= recover_thresh
            ):
                is_weak = False

    return round(running_score, 4), running_questions, is_weak, last_attempt_at


class WeaknessService:
    """Service orchestrating YC 9 weakness profiling, 70/30 recommendations, and Study Plan boosting."""

    def __init__(
        self,
        weakness_repo: WeaknessRepository,
        study_plan_repo: StudyPlanRepository | None = None,
    ) -> None:
        self.weakness_repo = weakness_repo
        self.study_plan_repo = study_plan_repo

    @staticmethod
    def _group_rows_into_scopes(
        rows: list[dict[str, Any]],
        chapter_map: dict[uuid.UUID, Any],
        clo_map: dict[uuid.UUID, Any],
    ) -> list[dict[str, Any]]:
        """Group graded answer rows into chapter scopes and CLO scopes with per-attempt buckets."""
        # key = (chapter_id, clo_id) -> {attempt_id -> attempt_bucket}
        scope_attempts: dict[
            tuple[uuid.UUID | None, uuid.UUID | None],
            dict[uuid.UUID, dict[str, Any]],
        ] = {}
        fallback_chapter_names: dict[uuid.UUID, str] = {}

        for row in rows:
            max_score = float(row.get("max_score") or 0.0)
            if max_score <= 0:
                continue
            ratio = max(0.0, min(1.0, float(row.get("score") or 0.0) / max_score))
            attempt_id = row["attempt_id"]
            graded_at = row.get("graded_at") or datetime.now(UTC)
            preset_type = row.get("preset_type")

            # 1) Chapter scope
            chapter_id = row.get("chapter_id")
            if chapter_id is not None:
                key = (chapter_id, None)
                att_map = scope_attempts.setdefault(key, {})
                bucket = att_map.setdefault(
                    attempt_id,
                    {
                        "attempt_id": attempt_id,
                        "graded_at": graded_at,
                        "preset_type": preset_type,
                        "ratios": [],
                    },
                )
                bucket["ratios"].append(ratio)
                if chapter_id not in fallback_chapter_names and row.get("chapter_name"):
                    ch_idx = row.get("chapter_index")
                    prefix = f"Chương {ch_idx}: " if ch_idx else ""
                    fallback_chapter_names[chapter_id] = f"{prefix}{row['chapter_name']}"

            # 2) CLO scopes
            for raw_clo in row.get("clo_ids") or []:
                try:
                    clo_uuid = uuid.UUID(str(raw_clo))
                except (ValueError, TypeError):
                    continue
                if clo_map and clo_uuid not in clo_map:
                    continue
                clo_key: tuple[uuid.UUID | None, uuid.UUID | None] = (None, clo_uuid)
                att_map = scope_attempts.setdefault(clo_key, {})
                bucket = att_map.setdefault(
                    attempt_id,
                    {
                        "attempt_id": attempt_id,
                        "graded_at": graded_at,
                        "preset_type": preset_type,
                        "ratios": [],
                    },
                )
                bucket["ratios"].append(ratio)

        evaluated: list[dict[str, Any]] = []
        for (chapter_id, clo_id), att_map in scope_attempts.items():
            ordered_attempts = sorted(
                att_map.values(),
                key=lambda a: a.get("graded_at") or datetime.min.replace(tzinfo=UTC),
            )
            w_score, q_cnt, is_weak, last_at = evaluate_scope_attempts(ordered_attempts)

            if chapter_id is not None:
                ch = chapter_map.get(chapter_id)
                if ch is not None:
                    topic_name = f"Chương {ch.chapter_index}: {ch.title}"
                else:
                    topic_name = fallback_chapter_names.get(chapter_id, "Chương học")
            else:
                clo = clo_map.get(clo_id) if clo_id else None
                if clo is not None:
                    short_desc = (clo.description or "").strip()
                    topic_name = (
                        f"[{clo.code}] {short_desc[:120]}"
                        if short_desc
                        else f"[{clo.code}]"
                    )
                else:
                    topic_name = "Chuẩn đầu ra (CLO)"

            evaluated.append(
                {
                    "chapter_id": chapter_id,
                    "clo_id": clo_id,
                    "topic_name": topic_name[:255],
                    "weighted_score": w_score,
                    "questions_answered": q_cnt,
                    "is_weak": is_weak,
                    "last_attempt_at": last_at,
                }
            )
        return evaluated

    async def recalculate_and_get_analysis(
        self,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
    ) -> CourseWeaknessAnalysisDTO:
        """Recalculate weakness profiles from graded history, persist via UPSERT, and return prioritized plan."""
        chapter_map, clo_map, course = await self.weakness_repo.get_chapter_and_clo_metadata(
            user_id=user_id,
            course_id=course_id,
        )
        if course is None:
            raise WeaknessCourseNotFoundError(f"Course {course_id} not found.")

        history_rows = await self.weakness_repo.fetch_graded_answer_history(
            user_id=user_id,
            course_id=course_id,
        )
        evaluated_rows = self._group_rows_into_scopes(history_rows, chapter_map, clo_map)
        await self.weakness_repo.upsert_course_profiles(
            user_id=user_id,
            course_id=course_id,
            rows=evaluated_rows,
        )

        # Rank weak items: lowest weighted_score first, with slight CLO priority tie-break
        weak_rows = [r for r in evaluated_rows if r["is_weak"]]
        weak_rows.sort(
            key=lambda r: (
                r["weighted_score"] - (0.03 if r["clo_id"] is not None else 0.0),
                -(r["questions_answered"]),
            )
        )
        rank_by_key: dict[tuple[uuid.UUID | None, uuid.UUID | None], int] = {
            (r["chapter_id"], r["clo_id"]): idx + 1 for idx, r in enumerate(weak_rows)
        }

        weak_chapter_ids = [
            str(r["chapter_id"]) for r in weak_rows if r["chapter_id"] is not None
        ]
        if weak_chapter_ids:
            rec_url = (
                f"/practice?course_id={course_id}&mode=weakness_70_30"
                f"&chapter_ids={','.join(weak_chapter_ids)}"
            )
        elif weak_rows:
            rec_url = f"/practice?course_id={course_id}&mode=weakness_70_30"
        else:
            rec_url = None

        all_dtos: list[WeaknessProfileDTO] = []
        weak_chapters: list[WeaknessProfileDTO] = []
        weak_clos: list[WeaknessProfileDTO] = []

        for r in evaluated_rows:
            ch_id = r["chapter_id"]
            clo_id = r["clo_id"]
            target_type = "chapter" if ch_id is not None else "clo"
            summary_url = (
                f"/courses/{course_id}/chapters/{ch_id}"
                if ch_id is not None
                else f"/courses/{course_id}"
            )
            practice_url = (
                f"/practice?course_id={course_id}&mode=weakness_70_30&chapter_ids={ch_id}"
                if ch_id is not None
                else f"/practice?course_id={course_id}&mode=weakness_70_30"
            )
            dto = WeaknessProfileDTO(
                course_id=course_id,
                target_type=target_type,
                chapter_id=ch_id,
                clo_id=clo_id,
                topic_name=r["topic_name"],
                weighted_score=r["weighted_score"],
                weighted_score_pct=round(r["weighted_score"] * 100.0, 1),
                questions_answered=r["questions_answered"],
                is_weak=r["is_weak"],
                priority_rank=rank_by_key.get((ch_id, clo_id)),
                last_attempt_at=r["last_attempt_at"],
                summary_url=summary_url,
                practice_url=practice_url,
            )
            all_dtos.append(dto)
            if dto.is_weak:
                if target_type == "chapter":
                    weak_chapters.append(dto)
                else:
                    weak_clos.append(dto)

        weak_chapters.sort(key=lambda d: (d.priority_rank or 999, d.weighted_score))
        weak_clos.sort(key=lambda d: (d.priority_rank or 999, d.weighted_score))
        all_dtos.sort(key=lambda d: (not d.is_weak, d.weighted_score))

        remediation_summary: str | None = None
        if weak_chapters or weak_clos:
            focus_names = [d.topic_name for d in (weak_chapters + weak_clos)[:3]]
            remediation_summary = (
                f"Phát hiện {len(weak_chapters) + len(weak_clos)} phần cần củng cố "
                f"({', '.join(focus_names)}). Gợi ý ôn lại tóm tắt chương và làm đề ôn bù 70% phần yếu + 30% củng cố."
            )

        return CourseWeaknessAnalysisDTO(
            course_id=course_id,
            course_name=course.name,
            weak_chapters=weak_chapters,
            weak_clos=weak_clos,
            all_profiles=all_dtos,
            recommended_practice_url=rec_url,
            remediation_summary=remediation_summary,
        )

    async def list_all_course_weaknesses(
        self,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID | None = None,
    ) -> list[CourseWeaknessAnalysisDTO]:
        """Return up-to-date weakness analysis for one course or all active courses of user_id."""
        if course_id is not None:
            return [
                await self.recalculate_and_get_analysis(
                    user_id=user_id,
                    course_id=course_id,
                )
            ]

        courses = await self.weakness_repo.list_user_courses_with_activity(user_id=user_id)
        results: list[CourseWeaknessAnalysisDTO] = []
        for course in courses:
            analysis = await self.recalculate_and_get_analysis(
                user_id=user_id,
                course_id=course.id,
            )
            if analysis.all_profiles:
                results.append(analysis)
        return results

    async def boost_study_plan_with_weaknesses(
        self,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        analysis: CourseWeaknessAnalysisDTO | None = None,
    ) -> StudyPlanBoostResultDTO:
        """Push top weak chapters/CLOs to the very top of the user's active Study Plan (Audit #34)."""
        if self.study_plan_repo is None:
            return StudyPlanBoostResultDTO(study_plan_id=None, items_added=0)

        resolved = analysis or await self.recalculate_and_get_analysis(
            user_id=user_id,
            course_id=course_id,
        )
        weak_targets = (resolved.weak_chapters + resolved.weak_clos)[:3]
        if not weak_targets:
            return StudyPlanBoostResultDTO(study_plan_id=None, items_added=0)

        # Audit #34: Strictly target status='active' plan; auto-create one if none exists
        active_plans, _ = await self.study_plan_repo.list_plans(
            user_id=user_id,
            skip=0,
            limit=1,
            status="active",
        )
        now = datetime.now(UTC)
        today = now.date()

        if active_plans:
            plan = active_plans[0]
        else:
            plan = await self.study_plan_repo.create_plan(
                user_id=user_id,
                name="Kế hoạch ôn tập ưu tiên phần yếu",
                description="Tự động tạo để ưu tiên củng cố các chương/CLO có điểm dưới ngưỡng mục tiêu.",
                start_date=today,
                end_date=today + timedelta(days=14),
                generated_by_ai=True,
                status="active",
            )

        # Audit #34: Only dedup against OPEN items so re-weakened topics can be re-added after completion
        open_items = [
            item
            for item in (getattr(plan, "items", None) or [])
            if item.status in OPEN_STUDY_ITEM_STATUSES
        ]
        existing_open_titles = {
            (item.title or "").strip().lower() for item in open_items
        }

        # Schedule earlier than the earliest open item so StudyPlan.items (scheduled_start ASC, display_order ASC)
        # places remediation tasks right at the top!
        earliest_open_start = min(
            (item.scheduled_start for item in open_items if item.scheduled_start is not None),
            default=None,
        )
        if earliest_open_start is not None and earliest_open_start > now + timedelta(hours=2):
            base_start = earliest_open_start - timedelta(hours=len(weak_targets) + 1)
            if base_start < now + timedelta(minutes=10):
                base_start = now + timedelta(minutes=10)
        else:
            base_start = now + timedelta(minutes=15)

        items_to_create: list[dict[str, Any]] = []
        added_titles: list[str] = []

        for idx, target in enumerate(weak_targets):
            title = f"[Ưu tiên ôn bù] {resolved.course_name}: {target.topic_name}"[:255]
            if title.strip().lower() in existing_open_titles:
                continue
            existing_open_titles.add(title.strip().lower())

            start_dt = base_start + timedelta(minutes=50 * idx)
            end_dt = start_dt + timedelta(minutes=45)
            description = (
                f"Điểm có trọng số hiện tại: {target.weighted_score_pct:.1f}% "
                f"({target.questions_answered} câu). "
                f"Bước 1: Xem lại tóm tắt ({target.summary_url}). "
                f"Bước 2: Luyện đề ôn bù 70/30 ({target.practice_url}) để đạt >= "
                f"{int(settings.weakness_recovery_threshold * 100)}%."
            )
            items_to_create.append(
                {
                    "course_id": course_id,
                    "title": title,
                    "description": description,
                    "scheduled_start": start_dt,
                    "scheduled_end": end_dt,
                    "status": "accepted",
                    "accepted_at": now,
                    "display_order": idx,
                }
            )
            added_titles.append(title)

        if not items_to_create:
            return StudyPlanBoostResultDTO(
                study_plan_id=plan.id,
                items_added=0,
                added_titles=[],
            )

        await self.study_plan_repo.add_items(plan.id, items_to_create)
        return StudyPlanBoostResultDTO(
            study_plan_id=plan.id,
            items_added=len(items_to_create),
            added_titles=added_titles,
        )


def get_weakness_service(
    weakness_repo: Annotated[WeaknessRepository, Depends(get_weakness_repo)],
    study_plan_repo: Annotated[StudyPlanRepository, Depends(get_study_plan_repo)],
) -> WeaknessService:
    """FastAPI dependency provider for WeaknessService."""
    return WeaknessService(
        weakness_repo=weakness_repo,
        study_plan_repo=study_plan_repo,
    )


__all__ = [
    "CourseWeaknessAnalysisDTO",
    "StudyPlanBoostResultDTO",
    "WeaknessCourseNotFoundError",
    "WeaknessProfileDTO",
    "WeaknessService",
    "evaluate_scope_attempts",
    "get_weakness_service",
]

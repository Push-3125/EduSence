"""Learning History & Weakness Personalization Service (YC 9).

Implements all YC 9 rules:
1. Aggregates ALL graded practice attempts (chapter quizzes, midterms, finals).
2. Computes recency-weighted mastery per Chapter and per CLO (exponential decay
   plus higher weight for final exams `1.6x` and midterms `1.3x`).
3. Weak flagging (`is_weak = True`):
   - `weighted_score < WEAKNESS_SCORE_THRESHOLD` (0.60)
   - AND `questions_answered >= WEAKNESS_MIN_QUESTIONS` (3)
4. Hysteresis recovery (`is_weak = False`):
   - Once flagged weak, only unflags when recent practice/weighted score reaches
     `>= WEAKNESS_RECOVERY_THRESHOLD` (0.75).
5. Produces prioritized review recommendations:
   - Ranked weak chapters/CLOs with direct links to chapter summaries
   - 70/30 review preset (70% weak scope + 30% reinforcement, progressive difficulty)
   - Automatic boost to the top of the user's Study Plan.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import Depends
from pydantic import BaseModel, Field

from app.core.config import settings
from app.repositories.study_plan_repo import StudyPlanRepository, get_study_plan_repo
from app.repositories.weakness_repo import WeaknessRepository, get_weakness_repo


class WeakItemDTO(BaseModel):
    """Single prioritized weak chapter or CLO with direct review link."""

    course_id: uuid.UUID
    chapter_id: uuid.UUID | None = None
    chapter_index: int | None = None
    clo_id: uuid.UUID | None = None
    clo_code: str | None = None
    label: str
    weighted_score: float = Field(ge=0.0, le=1.0)
    weighted_percentage: float = Field(ge=0.0, le=100.0)
    questions_answered: int = Field(ge=0)
    is_weak: bool = True
    priority_rank: int = 1
    summary_link: str
    last_attempt_at: datetime | None = None


class WeaknessReviewPlanDTO(BaseModel):
    """70/30 personalized remediation plan ready to launch in Practice tab."""

    weak_ratio: float = 0.70
    reinforcement_ratio: float = 0.30
    recommended_difficulty: str = "easy"
    difficulty_progression: list[str] = Field(default_factory=lambda: ["easy", "medium"])
    weak_chapter_ids: list[uuid.UUID] = Field(default_factory=list)
    weak_clo_ids: list[uuid.UUID] = Field(default_factory=list)
    practice_url: str = "/practice"
    summary_message: str = ""


class WeaknessAnalysisDTO(BaseModel):
    """Complete YC 9 weakness report and remediation plan."""

    course_id: uuid.UUID | None = None
    weak_items: list[WeakItemDTO] = Field(default_factory=list)
    all_items: list[WeakItemDTO] = Field(default_factory=list)
    has_weaknesses: bool = False
    weakness_threshold: float = 0.60
    recovery_threshold: float = 0.75
    min_questions: int = 3
    review_plan: WeaknessReviewPlanDTO | None = None


def _preset_weight(preset_type: str) -> float:
    """Assign higher importance to final exams and midterms per YC 9."""
    p = (preset_type or "").strip().lower()
    if p in ("final", "final_exam"):
        return 1.6
    if p in ("midterm", "midterm_exam"):
        return 1.3
    return 1.0


def compute_weighted_mastery(
    records: list[dict[str, Any]],
    *,
    previously_weak: bool = False,
    weak_threshold: float | None = None,
    recovery_threshold: float | None = None,
    min_questions: int | None = None,
) -> tuple[float, int, bool, datetime | None]:
    """Compute recency- and exam-weighted mastery score and hysteresis weakness flag.

    Args:
        records: Graded question answer records ordered newest-first (`score`, `max_score`, `preset_type`, `graded_at`).
        previously_weak: Whether this chapter/CLO was previously marked `is_weak=True`.

    Returns:
        Tuple of (weighted_score in [0, 1], questions_answered, is_weak, last_attempt_at).
    """
    w_th = settings.weakness_score_threshold if weak_threshold is None else weak_threshold
    r_th = settings.weakness_recovery_threshold if recovery_threshold is None else recovery_threshold
    min_q = settings.weakness_min_questions if min_questions is None else min_questions

    if not records:
        return 0.0, 0, False, None

    # Sort newest first to apply exponential recency decay cleanly
    ordered = sorted(
        records,
        key=lambda r: r.get("graded_at") or datetime.min.replace(tzinfo=UTC),
        reverse=True,
    )
    total_weight = 0.0
    weighted_sum = 0.0
    decay = 0.85

    for rank, rec in enumerate(ordered):
        max_sc = max(1e-6, float(rec.get("max_score", 1.0)))
        ratio = max(0.0, min(1.0, float(rec.get("score", 0.0)) / max_sc))
        w = (decay ** rank) * _preset_weight(str(rec.get("preset_type", "custom")))
        weighted_sum += ratio * w
        total_weight += w

    weighted_score = round(weighted_sum / total_weight, 4) if total_weight > 0 else 0.0
    count = len(ordered)
    last_at = ordered[0].get("graded_at")

    # Compute most recent attempt score on this bucket to allow clean recovery when retrying
    latest_attempt_id = ordered[0].get("attempt_id")
    if latest_attempt_id is not None:
        latest_recs = [r for r in ordered if r.get("attempt_id") == latest_attempt_id]
        latest_ratio = sum(
            max(0.0, min(1.0, float(r["score"]) / max(1e-6, float(r["max_score"]))))
            for r in latest_recs
        ) / max(1, len(latest_recs))
    else:
        latest_ratio = weighted_score

    if count < min_q:
        is_weak = False
    elif previously_weak:
        # Hysteresis: remain weak until recovery threshold (>= 75%) is met
        is_weak = not (latest_ratio >= r_th or weighted_score >= r_th)
    else:
        is_weak = weighted_score < w_th

    return weighted_score, count, is_weak, last_at


class WeaknessService:
    """Computes, persists, and operationalizes student weakness profiles (YC 9)."""

    def __init__(
        self,
        weakness_repo: WeaknessRepository,
        study_plan_repo: StudyPlanRepository | None = None,
    ) -> None:
        self.weakness_repo = weakness_repo
        self.study_plan_repo = study_plan_repo

    async def recalculate_and_get_analysis(
        self,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID | None = None,
        persist: bool = True,
    ) -> WeaknessAnalysisDTO:
        """Recalculate weighted weakness profiles from full practice history and build 70/30 review plan."""
        rows = await self.weakness_repo.fetch_graded_answer_rows(
            user_id=user_id, course_id=course_id
        )
        existing = await self.weakness_repo.get_existing_profiles(
            user_id=user_id, course_id=course_id, only_weak=False
        )
        prev_weak_keys: set[tuple[uuid.UUID, uuid.UUID | None, uuid.UUID | None]] = {
            (p.course_id, p.chapter_id, p.clo_id) for p in existing if p.is_weak
        }

        by_course_chapter: dict[tuple[uuid.UUID, uuid.UUID], list[dict[str, Any]]] = defaultdict(list)
        by_course_clo: dict[tuple[uuid.UUID, uuid.UUID], list[dict[str, Any]]] = defaultdict(list)
        course_ids_seen: set[uuid.UUID] = set()
        if course_id is not None:
            course_ids_seen.add(course_id)

        for r in rows:
            cid = r["course_id"]
            course_ids_seen.add(cid)
            if r.get("chapter_id") is not None:
                by_course_chapter[(cid, r["chapter_id"])].append(r)
            for raw_clo in r.get("clo_ids") or []:
                try:
                    clo_uuid = uuid.UUID(str(raw_clo))
                    by_course_clo[(cid, clo_uuid)].append(r)
                except ValueError:
                    continue

        all_items: list[WeakItemDTO] = []
        profiles_by_course: dict[uuid.UUID, list[dict[str, Any]]] = defaultdict(list)

        for cid in course_ids_seen:
            chapters_map, clos_map = await self.weakness_repo.get_chapter_and_clo_metadata(
                course_id=cid
            )

            for (rcid, ch_id), recs in by_course_chapter.items():
                if rcid != cid:
                    continue
                was_weak = (cid, ch_id, None) in prev_weak_keys
                w_score, cnt, is_weak, last_at = compute_weighted_mastery(
                    recs, previously_weak=was_weak
                )
                ch_obj = chapters_map.get(ch_id)
                ch_idx = ch_obj.chapter_index if ch_obj else recs[0].get("chapter_index")
                ch_title = ch_obj.title if ch_obj else (recs[0].get("chapter_name") or "Chương học")
                label = f"Chương {ch_idx}: {ch_title}" if ch_idx else ch_title
                summary_link = f"/courses/{cid}/chapters/{ch_id}"

                profiles_by_course[cid].append(
                    {
                        "chapter_id": ch_id,
                        "clo_id": None,
                        "topic_name": label[:255],
                        "weighted_score": w_score,
                        "questions_answered": cnt,
                        "is_weak": is_weak,
                        "last_attempt_at": last_at,
                    }
                )
                all_items.append(
                    WeakItemDTO(
                        course_id=cid,
                        chapter_id=ch_id,
                        chapter_index=ch_idx,
                        label=label,
                        weighted_score=w_score,
                        weighted_percentage=round(w_score * 100, 1),
                        questions_answered=cnt,
                        is_weak=is_weak,
                        summary_link=summary_link,
                        last_attempt_at=last_at,
                    )
                )

            for (rcid, clo_id), recs in by_course_clo.items():
                if rcid != cid:
                    continue
                was_weak = (cid, None, clo_id) in prev_weak_keys
                w_score, cnt, is_weak, last_at = compute_weighted_mastery(
                    recs, previously_weak=was_weak
                )
                clo_obj = clos_map.get(clo_id)
                clo_code = clo_obj.code if clo_obj else "CLO"
                clo_desc = clo_obj.description if clo_obj else "Chuẩn đầu ra"
                label = f"[{clo_code}] {clo_desc[:120]}"
                summary_link = f"/courses/{cid}"

                profiles_by_course[cid].append(
                    {
                        "chapter_id": None,
                        "clo_id": clo_id,
                        "topic_name": label[:255],
                        "weighted_score": w_score,
                        "questions_answered": cnt,
                        "is_weak": is_weak,
                        "last_attempt_at": last_at,
                    }
                )
                all_items.append(
                    WeakItemDTO(
                        course_id=cid,
                        clo_id=clo_id,
                        clo_code=clo_code,
                        label=label,
                        weighted_score=w_score,
                        weighted_percentage=round(w_score * 100, 1),
                        questions_answered=cnt,
                        is_weak=is_weak,
                        summary_link=summary_link,
                        last_attempt_at=last_at,
                    )
                )

        if persist:
            for cid, prof_list in profiles_by_course.items():
                await self.weakness_repo.replace_course_profiles(
                    user_id=user_id, course_id=cid, profiles=prof_list
                )

        # Rank lowest score first, prioritizing CLO-linked gaps
        all_items.sort(key=lambda x: (x.weighted_score, 0 if x.clo_id else 1))
        weak_items = [item for item in all_items if item.is_weak]
        for rank, item in enumerate(weak_items, start=1):
            item.priority_rank = rank

        review_plan: WeaknessReviewPlanDTO | None = None
        if weak_items:
            weak_ch_ids = list(
                dict.fromkeys(item.chapter_id for item in weak_items if item.chapter_id is not None)
            )
            weak_clo_ids = list(
                dict.fromkeys(item.clo_id for item in weak_items if item.clo_id is not None)
            )
            target_cid = course_id or weak_items[0].course_id
            ch_param = ",".join(str(c) for c in weak_ch_ids)
            practice_url = f"/practice?course_id={target_cid}&mode=weakness_70_30"
            if ch_param:
                practice_url += f"&chapter_ids={ch_param}"
            review_plan = WeaknessReviewPlanDTO(
                weak_ratio=0.70,
                reinforcement_ratio=0.30,
                recommended_difficulty="easy",
                difficulty_progression=["easy", "medium"],
                weak_chapter_ids=weak_ch_ids,
                weak_clo_ids=weak_clo_ids,
                practice_url=practice_url,
                summary_message=(
                    f"Phát hiện {len(weak_items)} phần kiến thức yếu (< {int(settings.weakness_score_threshold * 100)}%). "
                    "Đề xuất ôn tập theo lộ trình 70% phần yếu + 30% củng cố (độ khó Cơ bản → Vận dụng)."
                ),
            )

        return WeaknessAnalysisDTO(
            course_id=course_id,
            weak_items=weak_items,
            all_items=all_items,
            has_weaknesses=bool(weak_items),
            weakness_threshold=settings.weakness_score_threshold,
            recovery_threshold=settings.weakness_recovery_threshold,
            min_questions=settings.weakness_min_questions,
            review_plan=review_plan,
        )

    async def boost_study_plan_with_weaknesses(
        self,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
    ) -> int:
        """Push top weak chapters/CLOs to the very front of the user's active Study Plan (YC 9)."""
        if self.study_plan_repo is None:
            return 0
        analysis = await self.recalculate_and_get_analysis(
            user_id=user_id, course_id=course_id, persist=True
        )
        if not analysis.weak_items:
            return 0

        plans, _ = await self.study_plan_repo.list_plans(user_id=user_id, skip=0, limit=5)
        target_plan = next((p for p in plans if p.status == "active"), None) or (
            plans[0] if plans else None
        )
        if target_plan is None:
            return 0

        existing_titles = {
            (it.title or "").strip().lower() for it in (getattr(target_plan, "items", None) or [])
        }
        now = datetime.now(UTC)
        items_to_add: list[dict[str, Any]] = []
        for idx, item in enumerate(analysis.weak_items[:3]):
            title = f"[Ưu tiên ôn bù] {item.label}"[:255]
            if title.lower() in existing_titles:
                continue
            start_dt = (now + timedelta(hours=2 + idx * 24)).replace(
                minute=0, second=0, microsecond=0
            )
            items_to_add.append(
                {
                    "course_id": course_id,
                    "title": title,
                    "description": (
                        f"Điểm trung bình có trọng số hiện tại: {item.weighted_percentage:.0f}% "
                        f"({item.questions_answered} câu). Xem lại tóm tắt tại {item.summary_link} "
                        "và làm đề ôn bù 70/30 để đạt >= 75%."
                    ),
                    "scheduled_start": start_dt,
                    "scheduled_end": start_dt + timedelta(minutes=60),
                    "display_order": 0,
                }
            )
        if not items_to_add:
            return 0
        await self.study_plan_repo.add_items(plan_id=target_plan.id, items_data=items_to_add)
        return len(items_to_add)


async def get_weakness_service(
    weakness_repo: Annotated[WeaknessRepository, Depends(get_weakness_repo)],
    study_plan_repo: Annotated[StudyPlanRepository, Depends(get_study_plan_repo)],
) -> WeaknessService:
    return WeaknessService(
        weakness_repo=weakness_repo,
        study_plan_repo=study_plan_repo,
    )

"""Unit tests for WeaknessService (YC 9, Audit #9, #34, #35, #36)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from app.services.weakness_service import WeaknessService, evaluate_scope_attempts


def test_per_attempt_decay_and_hysteresis_rules() -> None:
    t1 = datetime(2026, 5, 1, 10, 0, tzinfo=UTC)
    t2 = datetime(2026, 5, 2, 10, 0, tzinfo=UTC)
    t3 = datetime(2026, 5, 3, 10, 0, tzinfo=UTC)
    t4 = datetime(2026, 5, 4, 10, 0, tzinfo=UTC)

    # 1. Under min_questions (only 2 questions at 0%) -> NOT weak yet
    score0, cnt0, weak0, _ = evaluate_scope_attempts(
        [{"attempt_id": uuid.uuid4(), "graded_at": t1, "preset_type": "chapter_review", "ratios": [0.0, 0.0]}],
        score_threshold=0.60,
        recovery_threshold=0.75,
        min_questions=3,
    )
    assert cnt0 == 2 and weak0 is False and score0 == 0.0

    # 2. Attempt 1: 3 questions at 40% -> flagged is_weak = True
    att1 = {"attempt_id": uuid.uuid4(), "graded_at": t1, "preset_type": "chapter_review", "ratios": [0.4, 0.4, 0.4]}
    score1, cnt1, weak1, _ = evaluate_scope_attempts([att1])
    assert cnt1 == 3 and weak1 is True and score1 == pytest.approx(0.4, abs=1e-3)

    # 3. Attempt 2: retry at 66% -> MUST remain is_weak = True (hysteresis < 75%)
    att2 = {"attempt_id": uuid.uuid4(), "graded_at": t2, "preset_type": "chapter_review", "ratios": [0.66, 0.66, 0.66]}
    _, _, weak2, _ = evaluate_scope_attempts([att1, att2])
    assert weak2 is True

    # 4. Attempt 3: 1 lucky question at 100% (< min_questions=3) -> MUST NOT clear weakness (Audit #35)
    att3 = {"attempt_id": uuid.uuid4(), "graded_at": t3, "preset_type": "chapter_review", "ratios": [1.0]}
    _, _, weak3, _ = evaluate_scope_attempts([att1, att2, att3])
    assert weak3 is True

    # 5. Attempt 4: 3 questions at 85% (>= 75% and >= min_questions) -> recovers (is_weak = False)
    att4 = {"attempt_id": uuid.uuid4(), "graded_at": t4, "preset_type": "chapter_review", "ratios": [0.85, 0.85, 0.85]}
    _, cnt4, weak4, _ = evaluate_scope_attempts([att1, att2, att3, att4])
    assert cnt4 == 10 and weak4 is False


def test_equal_weight_within_same_attempt_no_row_order_bias() -> None:
    """Audit #35: all questions inside the same attempt share identical attempt weight."""
    t1 = datetime(2026, 5, 1, 10, 0, tzinfo=UTC)
    forward = [{"attempt_id": uuid.uuid4(), "graded_at": t1, "preset_type": "midterm", "ratios": [0.0, 0.0, 1.0, 1.0]}]
    reversed_order = [{"attempt_id": uuid.uuid4(), "graded_at": t1, "preset_type": "midterm", "ratios": [1.0, 1.0, 0.0, 0.0]}]  # noqa: E501
    s_fwd, _, _, _ = evaluate_scope_attempts(forward)
    s_rev, _, _, _ = evaluate_scope_attempts(reversed_order)
    assert s_fwd == pytest.approx(0.5, abs=1e-4)
    assert s_rev == pytest.approx(0.5, abs=1e-4)


@pytest.mark.asyncio
async def test_study_plan_boost_targets_active_plan_puts_first_and_allows_readd_after_completion() -> None:
    """Audit #34: pushes weak topics ahead of earliest open item, uses status='accepted', re-adds if prior completed."""
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    ch1_id = uuid.uuid4()
    plan_id = uuid.uuid4()
    now = datetime.now(UTC)

    existing_open_start = now + timedelta(days=2)
    existing_items = [
        SimpleNamespace(
            title="[Ưu tiên ôn bù] Giải thuật: Chương 1: Độ phức tạp",
            status="completed",  # completed earlier -> MUST NOT block re-adding when re-weakened!
            scheduled_start=now - timedelta(days=1),
        ),
        SimpleNamespace(
            title="Học Chương 3",
            status="accepted",
            scheduled_start=existing_open_start,
        ),
    ]
    active_plan = SimpleNamespace(id=plan_id, status="active", items=existing_items)
    added_batches: list[list[dict[str, Any]]] = []

    class _FakeStudyPlanRepo:
        async def list_plans(self, user_id, skip=0, limit=1, status=None):
            assert status == "active"
            return ([active_plan], 1)

        async def add_items(self, pid, items_data):
            assert pid == plan_id
            added_batches.append(items_data)
            return []

    class _FakeWeaknessRepo:
        async def get_chapter_and_clo_metadata(self, user_id, course_id):
            ch = SimpleNamespace(id=ch1_id, chapter_index=1, title="Độ phức tạp")
            course = SimpleNamespace(id=course_id, name="Giải thuật")
            return ({ch1_id: ch}, {}, course)

        async def fetch_graded_answer_history(self, user_id, course_id=None):
            att = uuid.uuid4()
            return [
                {
                    "attempt_id": att,
                    "course_id": course_id,
                    "preset_type": "chapter_review",
                    "graded_at": now,
                    "question_id": uuid.uuid4(),
                    "chapter_id": ch1_id,
                    "chapter_index": 1,
                    "chapter_name": "Độ phức tạp",
                    "clo_ids": [],
                    "score": 1.0,
                    "max_score": 5.0,
                }
                for _ in range(4)
            ]

        async def upsert_course_profiles(self, user_id, course_id, rows):
            return []

    svc = WeaknessService(
        weakness_repo=_FakeWeaknessRepo(),  # type: ignore[arg-type]
        study_plan_repo=_FakeStudyPlanRepo(),  # type: ignore[arg-type]
    )
    boost = await svc.boost_study_plan_with_weaknesses(user_id=user_id, course_id=course_id)
    assert boost.study_plan_id == plan_id
    assert boost.items_added == 1
    assert len(added_batches) == 1
    item = added_batches[0][0]
    assert item["status"] == "accepted"
    assert item["accepted_at"] is not None
    assert item["display_order"] == 0
    assert item["scheduled_start"] < existing_open_start
    assert item["scheduled_end"] > item["scheduled_start"]

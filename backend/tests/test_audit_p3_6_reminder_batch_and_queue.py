"""Regression tests for P3.6 [M5]: Batch IN dedup query, per-item commit, and async email queue."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.worker.idempotency import IdempotencyGuard, set_idempotency_guard
from app.worker.tasks.reminder_tasks import scan_upcoming_exam_reminders


def test_p3_6_batch_dedup_and_error_on_item_3_does_not_resend_items_1_and_2() -> None:
    """Items 1-2 commit before enqueueing; if item 3 enqueue fails, next run skips items 1-2."""
    now = datetime.now(UTC)
    course = SimpleNamespace(id=uuid.uuid4(), user_id=uuid.uuid4(), name="Distributed Systems")
    exams = [
        (
            SimpleNamespace(
                id=uuid.uuid4(),
                course_id=course.id,
                title=f"Exam {i}",
                exam_at=now + timedelta(days=1),
                duration_minutes=60,
                location="Room 101",
            ),
            course,
            f"student{i}@edusense.vn",
        )
        for i in range(1, 4)
    ]

    committed_dedup: set[tuple[uuid.UUID, str]] = set()
    staged_dedup: list[tuple[uuid.UUID, str]] = []
    batch_lookup_calls = 0

    fake_exam_repo = MagicMock()
    fake_exam_repo.list_exams_between = AsyncMock(return_value=exams)

    fake_notif_repo = MagicMock()

    async def _list_existing(*, channel: str, deduplication_keys: list[str]) -> set[tuple[uuid.UUID, str]]:
        nonlocal batch_lookup_calls
        batch_lookup_calls += 1
        return {pair for pair in committed_dedup if pair[1] in deduplication_keys}

    async def _create(**kwargs: object) -> None:
        staged_dedup.append((kwargs["user_id"], str(kwargs["deduplication_key"])))  # type: ignore[arg-type]

    fake_notif_repo.list_existing_dedup_keys = AsyncMock(side_effect=_list_existing)
    fake_notif_repo.exists_by_dedup_key = AsyncMock(side_effect=AssertionError("Must not do N+1 lookup!"))
    fake_notif_repo.create = AsyncMock(side_effect=_create)

    @asynccontextmanager
    async def _fake_session():
        sess = MagicMock()

        async def _commit() -> None:
            committed_dedup.update(staged_dedup)
            staged_dedup.clear()

        sess.commit = AsyncMock(side_effect=_commit)
        yield sess

    enqueued_emails: list[str] = []
    enqueue_attempt = 0

    fake_queue = MagicMock()

    def _enqueue_email(**kwargs: object) -> str:
        nonlocal enqueue_attempt
        enqueue_attempt += 1
        if enqueue_attempt == 3:
            raise ConnectionError("Redis broker hiccup on item 3")
        enqueued_emails.append(str(kwargs["to_email"]))
        return f"task-{enqueue_attempt}"

    fake_queue.enqueue_email = MagicMock(side_effect=_enqueue_email)

    store: dict[str, str] = {}

    class _MemRedis:
        def set(self, k: str, v: str, nx: bool = False, ex: int | None = None) -> bool:
            if nx and k in store:
                return False
            store[k] = v
            return True

        def get(self, k: str) -> str | None:
            return store.get(k)

        def delete(self, *keys: str) -> int:
            for k in keys:
                store.pop(k, None)
            return len(keys)

    set_idempotency_guard(IdempotencyGuard(redis_client=_MemRedis()))  # type: ignore[arg-type]
    try:
        with (
            patch("app.worker.tasks.reminder_tasks.async_session_factory", side_effect=_fake_session),
            patch("app.worker.tasks.reminder_tasks.ExamRepository", return_value=fake_exam_repo),
            patch("app.worker.tasks.reminder_tasks.NotificationRepository", return_value=fake_notif_repo),
            patch("app.worker.tasks.reminder_tasks.get_queue_client", return_value=fake_queue),
        ):
            res1 = scan_upcoming_exam_reminders(days_ahead=3, run_key="run_p3_6_1")
            assert res1["scanned"] == 3
            assert res1["sent"] == 2  # item 3 enqueue failed
            assert batch_lookup_calls == 1

            # Second run: items 1 & 2 must NOT be re-enqueued (already committed!)
            res2 = scan_upcoming_exam_reminders(days_ahead=3, run_key="run_p3_6_2")
            assert res2["skipped"] == 3
            assert res2["sent"] == 0
            assert enqueued_emails == ["student1@edusense.vn", "student2@edusense.vn"]
    finally:
        set_idempotency_guard(None)

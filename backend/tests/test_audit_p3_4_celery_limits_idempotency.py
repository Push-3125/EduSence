"""Regression tests for P3.4 [H15][H16]: Celery time limits, deterministic Beat keys, atomic idempotency."""

from __future__ import annotations

import threading
import time
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.repositories.job_repo import TaskIdempotencyRepository
from app.worker.celery_app import celery_app
from app.worker.idempotency import IdempotencyGuard, IdempotencyStatus
from app.worker.tasks import payment_tasks, reminder_tasks


def test_p3_4_all_project_celery_tasks_have_time_limits() -> None:
    """Every EduSense Celery task must define soft_time_limit and time_limit (hard >= soft + 60)."""
    project_tasks = [
        (name, task)
        for name, task in celery_app.tasks.items()
        if name.startswith("app.worker.")
    ]
    assert len(project_tasks) >= 15
    for name, task in project_tasks:
        assert task.soft_time_limit is not None, f"{name} missing soft_time_limit"
        assert task.time_limit is not None, f"{name} missing time_limit"
        assert task.time_limit >= task.soft_time_limit + 60, (
            f"{name}: time_limit ({task.time_limit}) must be >= soft_time_limit + 60"
        )


def test_p3_4_beat_idempotency_keys_are_deterministic_within_bucket() -> None:
    """Calling Beat key extractors twice in the same time bucket yields identical keys (no uuid4)."""
    k1 = payment_tasks._extract_payment_sweep_key()
    k2 = payment_tasks._extract_payment_sweep_key()
    assert k1 == k2

    r1 = payment_tasks._extract_reconcile_key()
    r2 = payment_tasks._extract_reconcile_key()
    assert r1 == r2

    e1 = reminder_tasks._extract_exam_reminder_key()
    e2 = reminder_tasks._extract_exam_reminder_key()
    assert e1 == e2


def test_p3_4_idempotency_guard_atomic_acquire_single_winner() -> None:
    """Concurrent acquire() on the same FAILED/new key must grant ownership to exactly one caller."""

    class _AtomicFakeRedis:
        def __init__(self) -> None:
            self._lock = threading.Lock()
            self._store: dict[str, str] = {}
            self.eval_calls = 0

        def eval(self, _script: str, _numkeys: int, key: str, new_val: str, _ttl: int) -> int:
            with self._lock:
                self.eval_calls += 1
                cur = self._store.get(key)
                if cur is None or cur.upper() in ("PENDING", "FAILED"):
                    self._store[key] = new_val
                    return 1
                return 0

        def set(self, key: str, value: str, nx: bool = False, ex: int | None = None) -> bool:
            with self._lock:
                if nx and key in self._store:
                    return False
                self._store[key] = value
                return True

        def get(self, key: str) -> str | None:
            # Yield between GET and SET to expose non-atomic TOCTOU windows deterministically
            time.sleep(0.01)
            with self._lock:
                return self._store.get(key)

    redis = _AtomicFakeRedis()
    guard = IdempotencyGuard(redis_client=redis)  # type: ignore[arg-type]

    # Pre-mark FAILED to test the previous TOCTOU window (FAILED -> IN_PROGRESS)
    full_key = guard.resolve_key("bucket-1", "beat_task")
    redis._store[full_key] = IdempotencyStatus.FAILED.value

    results: list[bool] = []
    barrier = threading.Barrier(8)

    def _worker() -> None:
        barrier.wait()
        results.append(guard.acquire("bucket-1", task_name="beat_task"))

    threads = [threading.Thread(target=_worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert results.count(True) == 1, f"Expected exactly 1 winner, got {results}"
    assert results.count(False) == 7
    assert redis.eval_calls == 8


@pytest.mark.asyncio
async def test_p3_4_task_idempotency_repo_uses_atomic_on_conflict_returning() -> None:
    """TaskIdempotencyRepository.acquire executes a single INSERT ... ON CONFLICT DO UPDATE RETURNING."""
    executed_sql: list[str] = []

    class _FakeResult:
        def __init__(self, val: object) -> None:
            self._val = val

        def scalar_one_or_none(self) -> object:
            return self._val

    call_count = 0

    async def _fake_execute(stmt: object, *_a: object, **_kw: object) -> _FakeResult:
        nonlocal call_count
        call_count += 1
        executed_sql.append(str(stmt))
        return _FakeResult("row-id-1" if call_count == 1 else None)

    session = MagicMock()
    session.execute = AsyncMock(side_effect=_fake_execute)
    repo = TaskIdempotencyRepository(session)

    assert await repo.acquire("same-key", "exam_scan") is True
    assert await repo.acquire("same-key", "exam_scan") is False
    assert "ON CONFLICT" in executed_sql[0].upper()
    assert "RETURNING" in executed_sql[0].upper()

"""Regression tests for P3.2 [M8]: Unified worker async_runner and zero get_event_loop() in app/."""

from __future__ import annotations

import asyncio
from pathlib import Path

from app.worker import async_runner

APP_ROOT = Path(__file__).resolve().parent.parent / "app"


def test_p3_2_zero_get_event_loop_calls_in_app() -> None:
    """No module under backend/app/ may call deprecated asyncio.get_event_loop()."""
    matches: list[str] = []
    for py_file in sorted(APP_ROOT.rglob("*.py")):
        text = py_file.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), start=1):
            if "get_event_loop(" in line:
                rel = py_file.relative_to(APP_ROOT).as_posix()
                matches.append(f"{rel}:{lineno}: {line.strip()}")
    assert not matches, f"Deprecated get_event_loop() found in app/: {matches}"


def test_p3_2_run_async_reuses_same_worker_loop_across_invocations() -> None:
    """Running two tasks sequentially in the same process uses the same event loop cleanly."""
    seen_loops: list[int] = []

    async def _sample_task(value: int) -> int:
        await asyncio.sleep(0)
        seen_loops.append(id(asyncio.get_running_loop()))
        return value * 2

    res1 = async_runner.run_async(lambda: _sample_task(21))
    res2 = async_runner.run_async(_sample_task(10))
    assert res1 == 42
    assert res2 == 20
    assert seen_loops[0] == seen_loops[1]

    # Simulate worker_process_shutdown and verify clean re-init on next call
    async_runner._on_worker_process_shutdown()
    assert async_runner._worker_loop is None
    res3 = async_runner.run_async(lambda: _sample_task(5))
    assert res3 == 10

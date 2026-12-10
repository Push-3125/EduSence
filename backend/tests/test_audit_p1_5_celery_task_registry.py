"""Regression tests for P1.5 [H15]: Every dispatched/scheduled Celery task name must exist in celery_app.tasks."""

from __future__ import annotations

import ast
from pathlib import Path

from app.worker.celery_app import celery_app

APP_ROOT = Path(__file__).resolve().parent.parent / "app"


def _collect_dispatched_task_names() -> list[tuple[str, int, str]]:
    """Scan backend/app for literal task names passed to send_task/dispatch_task/apply_async."""
    found: list[tuple[str, int, str]] = []
    for py_file in sorted(APP_ROOT.rglob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func_name: str | None = None
            if isinstance(node.func, ast.Attribute):
                func_name = node.func.attr
            elif isinstance(node.func, ast.Name):
                func_name = node.func.id

            if func_name not in {"send_task", "dispatch_task"}:
                continue

            task_arg = None
            if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                task_arg = node.args[0].value
            else:
                for kw in node.keywords:
                    if (
                        kw.arg in {"name", "task_name"}
                        and isinstance(kw.value, ast.Constant)
                        and isinstance(kw.value.value, str)
                    ):
                        task_arg = kw.value.value
                        break

            if task_arg and task_arg.startswith("app.worker."):
                rel = py_file.relative_to(APP_ROOT).as_posix()
                found.append((rel, node.lineno, task_arg))
    return found


def test_p1_5_all_dispatched_task_names_are_registered() -> None:
    """Every literal task name sent via send_task/dispatch_task must exist in celery_app.tasks."""
    registered = set(celery_app.tasks.keys())
    dispatched = _collect_dispatched_task_names()
    assert dispatched, "Expected at least one dispatched task call in app/"

    missing = [
        f"{rel}:{lineno} -> {task_name}"
        for rel, lineno, task_name in dispatched
        if task_name not in registered
    ]
    assert not missing, f"Unregistered Celery task names dispatched: {missing}"


def test_p1_5_all_beat_schedule_tasks_are_registered() -> None:
    """Every task configured in celery_app.conf.beat_schedule must exist in celery_app.tasks."""
    registered = set(celery_app.tasks.keys())
    beat_schedule = celery_app.conf.beat_schedule or {}
    assert beat_schedule

    missing = [
        f"{schedule_name} -> {cfg.get('task')}"
        for schedule_name, cfg in beat_schedule.items()
        if cfg.get("task") not in registered
    ]
    assert not missing, f"Unregistered Celery Beat tasks: {missing}"

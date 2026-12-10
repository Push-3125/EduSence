"""Regression tests for P3.1 [R2.1]: Dead NotebookLM sync Celery task removed; chat failover preserved."""

from __future__ import annotations

from app.providers.notebooklm_provider import get_notebooklm_provider
from app.worker.celery_app import celery_app
from app.worker.tasks import notebook_tasks


def test_p3_1_dead_notebook_sync_task_not_registered() -> None:
    """sync_course_document_to_notebooklm_task must not exist or be registered in Celery."""
    assert not hasattr(notebook_tasks, "sync_course_document_to_notebooklm_task")
    assert "app.worker.tasks.notebook.sync_course_document" not in celery_app.tasks


def test_p3_1_notebooklm_chat_failover_provider_still_preserved() -> None:
    """NotebookLM runtime chat failover provider must remain intact."""
    assert callable(get_notebooklm_provider)

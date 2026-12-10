"""Deprecated NotebookLM background sync module (P3.1 [R2.1]).

`sync_course_document_to_notebooklm_task` was removed because background NotebookLM
document synchronization is no longer a product feature. Runtime NotebookLM chat
failover (`chat_orchestrator`, `notebooklm_provider`, `notebook_mapping_repo`) is
preserved separately.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger("edusense.worker.notebook")


def enqueue_notebooklm_sync(*_args: Any, **_kwargs: Any) -> bool:
    """No-op shim kept for backward compatibility; background NotebookLM sync is removed."""
    logger.debug("Ignoring enqueue_notebooklm_sync: background NotebookLM sync task is removed.")
    return False


__all__ = ["enqueue_notebooklm_sync"]

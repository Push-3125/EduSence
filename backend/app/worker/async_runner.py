"""Unified per-process asyncio event-loop runner for Celery prefork workers (P3.2 [M8]).

Guarantees:
- Each Celery child process owns exactly ONE persistent event loop created on
  `worker_process_init` (or lazily on first `run_async()` when invoked outside
  Celery prefork, e.g. unit tests / eager mode).
- Uses explicit new_event_loop / get_running_loop without deprecated implicit loop lookup.
- On `worker_process_shutdown`, cleanly disposes the worker AsyncEngine, closes
  shared Redis/HTTP/AI clients, and closes the event loop.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
from collections.abc import Callable, Coroutine
from concurrent.futures import ThreadPoolExecutor
from typing import Any, TypeVar

from celery.signals import worker_process_init, worker_process_shutdown  # type: ignore

from app.core.ai_types import start_llm_usage_scope

logger = logging.getLogger("edusense.worker.async_runner")

T = TypeVar("T")

_worker_loop: asyncio.AbstractEventLoop | None = None


def is_worker_process() -> bool:
    """Return True if executing inside a Celery worker child process or its runner loop."""
    if _worker_loop is None or _worker_loop.is_closed():
        return False
    try:
        return asyncio.get_running_loop() is _worker_loop
    except RuntimeError:
        return False


def get_worker_loop() -> asyncio.AbstractEventLoop:
    """Return the persistent event loop for the current worker process."""
    global _worker_loop
    from app.core.database import set_worker_event_loop_id

    if _worker_loop is None or _worker_loop.is_closed():
        _worker_loop = asyncio.new_event_loop()
        asyncio.set_event_loop(_worker_loop)
    set_worker_event_loop_id(id(_worker_loop))
    return _worker_loop


def run_async(
    coro_or_factory: Coroutine[Any, Any, T] | Callable[[], Coroutine[Any, Any, T]],
) -> T:
    """Run an async coroutine (or zero-arg coroutine factory) from sync Celery task code."""
    try:
        running = asyncio.get_running_loop()
    except RuntimeError:
        running = None

    if running is not None and running.is_running():
        # Eager/test invocation inside an active asyncio loop: execute in a dedicated thread.
        def _thread_entry() -> T:
            coro = coro_or_factory() if callable(coro_or_factory) else coro_or_factory
            with start_llm_usage_scope():
                return asyncio.run(coro)

        with ThreadPoolExecutor(max_workers=1) as executor:
            return executor.submit(_thread_entry).result()

    loop = get_worker_loop()
    coro = coro_or_factory() if callable(coro_or_factory) else coro_or_factory
    if not inspect.iscoroutine(coro):
        raise TypeError("run_async expects a coroutine or a zero-arg coroutine factory.")
    with start_llm_usage_scope():
        return loop.run_until_complete(coro)


async def _shutdown_worker_resources() -> None:
    """Close shared async pools bound to this worker child's event loop."""
    from app.clients.ai_client import close_ai_client
    from app.clients.redis_client import close_redis_client, close_shared_http_client
    from app.core.database import dispose_worker_engine

    for closer in (
        dispose_worker_engine,
        close_ai_client,
        close_shared_http_client,
        close_redis_client,
    ):
        try:
            await closer()
        except Exception as exc:
            logger.debug("Worker shutdown cleanup (%s) warning: %s", closer.__name__, exc)


@worker_process_init.connect
def _on_worker_process_init(**_kwargs: Any) -> None:
    """Initialize a dedicated event loop right after Celery forks a worker child."""
    global _worker_loop
    from app.core.database import set_worker_event_loop_id

    _worker_loop = asyncio.new_event_loop()
    asyncio.set_event_loop(_worker_loop)
    set_worker_event_loop_id(id(_worker_loop))
    logger.debug("Initialized Celery worker child event loop.")


@worker_process_shutdown.connect
def _on_worker_process_shutdown(**_kwargs: Any) -> None:
    """Dispose worker DB engine + async clients and close the child event loop."""
    global _worker_loop
    from app.core.database import set_worker_event_loop_id

    if _worker_loop is not None and not _worker_loop.is_closed():
        try:
            _worker_loop.run_until_complete(_shutdown_worker_resources())
        except Exception as exc:
            logger.warning("Error during worker async shutdown cleanup: %s", exc)
        finally:
            _worker_loop.close()
    _worker_loop = None
    set_worker_event_loop_id(None)


__all__ = [
    "get_worker_loop",
    "is_worker_process",
    "run_async",
]

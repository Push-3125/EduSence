"""Shared Circuit Breaker for EduSense external and internal service calls (P3.9 [M4]).

Lives in `app.core` so both `app.clients` and `app.providers` share a single
implementation without violating layer boundaries.
"""

from __future__ import annotations

import enum
import inspect
import logging
import threading
import time
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from app.core.config import settings

logger = logging.getLogger("edusense.core.circuit_breaker")

T = TypeVar("T")


class CircuitState(str, enum.Enum):
    """States of the circuit breaker."""

    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


class CircuitBreakerOpenError(Exception):
    """Raised when an operation is rejected because the circuit is OPEN or probe-locked."""

    def __init__(
        self,
        message: str = "Circuit breaker is OPEN. Calls are temporarily blocked.",
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class CircuitBreaker:
    """Thread-safe circuit breaker with single-probe HALF_OPEN and optional Redis sync."""

    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: float = 30.0,
        half_open_success_threshold: int = 2,
        *,
        name: str | None = None,
        use_redis: bool = False,
        probe_ttl_seconds: int | None = None,
    ) -> None:
        self.failure_threshold = max(1, failure_threshold)
        self.recovery_timeout = max(0.0, float(recovery_timeout))
        self.half_open_success_threshold = max(1, half_open_success_threshold)
        self.name = (name or "").strip().lower() or None
        self._use_redis = bool(use_redis and self.name)
        default_probe_ttl = max(90, int(getattr(settings, "ollama_timeout_seconds", 75)) + 30)
        self.probe_ttl_seconds = max(30, int(probe_ttl_seconds or default_probe_ttl))

        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._last_failure_time: float | None = None
        self._half_open_in_flight = False
        self._lock = threading.Lock()

    @property
    def _redis_open_key(self) -> str:
        return f"edusense:cb:{self.name}:open_until"

    @property
    def _redis_probe_key(self) -> str:
        return f"edusense:cb:{self.name}:half_open_probe"

    def _check_and_update_state(self) -> CircuitState:
        """Evaluate state transitions based on elapsed time while holding self._lock."""
        if self._state == CircuitState.OPEN and self._last_failure_time is not None:
            elapsed = time.monotonic() - self._last_failure_time
            if elapsed >= self.recovery_timeout:
                logger.info(
                    "Circuit breaker[%s] transitioning OPEN -> HALF_OPEN (%.1fs >= %.1fs)",
                    self.name or "default",
                    elapsed,
                    self.recovery_timeout,
                )
                self._state = CircuitState.HALF_OPEN
                self._success_count = 0
                self._half_open_in_flight = False
        return self._state

    def _before_call(self) -> bool:
        """Pre-execution check. Returns True if caller acquired the HALF_OPEN probe slot."""
        with self._lock:
            state = self._check_and_update_state()
            if state == CircuitState.OPEN:
                now = time.monotonic()
                elapsed = now - (self._last_failure_time or now)
                retry_after = max(0.0, self.recovery_timeout - elapsed)
                raise CircuitBreakerOpenError(
                    f"Circuit breaker is OPEN. Calls blocked for another {retry_after:.1f}s",
                    retry_after=retry_after,
                )
            if state == CircuitState.HALF_OPEN:
                if self._half_open_in_flight:
                    raise CircuitBreakerOpenError(
                        "Circuit breaker is HALF_OPEN with a probe already in flight.",
                        retry_after=1.0,
                    )
                self._half_open_in_flight = True
                return True
            return False

    def _on_success(self) -> bool:
        """Post-execution hook. Returns True only if state transitioned from HALF_OPEN -> CLOSED."""
        with self._lock:
            self._half_open_in_flight = False
            if self._state == CircuitState.HALF_OPEN:
                self._success_count += 1
                if self._success_count >= self.half_open_success_threshold:
                    logger.info(
                        "Circuit breaker[%s] transitioning HALF_OPEN -> CLOSED",
                        self.name or "default",
                    )
                    self._state = CircuitState.CLOSED
                    self._failure_count = 0
                    self._success_count = 0
                    self._last_failure_time = None
                    return True
            elif self._state == CircuitState.CLOSED:
                self._failure_count = 0
            return False

    def _on_failure(self) -> None:
        """Post-execution hook called after an operation raises an unhandled exception."""
        with self._lock:
            self._half_open_in_flight = False
            now = time.monotonic()
            if self._state == CircuitState.HALF_OPEN:
                logger.warning(
                    "Circuit breaker[%s] probe failed in HALF_OPEN -> OPEN",
                    self.name or "default",
                )
                self._state = CircuitState.OPEN
                self._last_failure_time = now
                self._success_count = 0
            elif self._state == CircuitState.CLOSED:
                self._failure_count += 1
                if self._failure_count >= self.failure_threshold:
                    logger.warning(
                        "Circuit breaker[%s] threshold (%d) reached -> OPEN",
                        self.name or "default",
                        self.failure_threshold,
                    )
                    self._state = CircuitState.OPEN
                    self._last_failure_time = now
            elif self._state == CircuitState.OPEN:
                self._last_failure_time = now

    async def _redis_before_acall(self) -> bool:
        """Optional cross-worker Redis check for shared OPEN state and single HALF_OPEN probe."""
        if not self._use_redis:
            return False
        try:
            from app.clients.redis_client import get_redis_client

            redis = get_redis_client()
            raw_until = await redis.get(self._redis_open_key)
            if raw_until is not None:
                remaining = float(raw_until) - time.time()
                if remaining > 0.0:
                    raise CircuitBreakerOpenError(
                        f"Circuit breaker[{self.name}] is OPEN (shared). Retry in {remaining:.1f}s",
                        retry_after=remaining,
                    )
                acquired = await redis.set(
                    self._redis_probe_key,
                    "1",
                    nx=True,
                    ex=self.probe_ttl_seconds,
                )
                if not acquired:
                    raise CircuitBreakerOpenError(
                        f"Circuit breaker[{self.name}] HALF_OPEN probe active on another worker.",
                        retry_after=1.0,
                    )
                return True
        except CircuitBreakerOpenError:
            raise
        except Exception as exc:
            logger.debug("CircuitBreaker Redis pre-check skipped: %s", exc)
        return False

    async def _redis_sync_after(
        self,
        *,
        succeeded: bool,
        held_probe: bool,
        transitioned_to_closed: bool = False,
    ) -> None:
        """Sync state transitions back to Redis without issuing DEL on healthy CLOSED calls."""
        if not self._use_redis:
            return
        if succeeded and not held_probe and not transitioned_to_closed:
            return
        try:
            from app.clients.redis_client import get_redis_client

            redis = get_redis_client()
            if held_probe:
                await redis.delete(self._redis_probe_key)
            if succeeded and (held_probe or transitioned_to_closed) and self.state == CircuitState.CLOSED:
                await redis.delete(self._redis_open_key)
            elif not succeeded and self.state == CircuitState.OPEN:
                open_until = time.time() + self.recovery_timeout
                ttl = max(5, int(self.recovery_timeout) + 60)
                await redis.set(self._redis_open_key, f"{open_until:.3f}", ex=ttl)
        except Exception as exc:
            logger.debug("CircuitBreaker Redis sync skipped: %s", exc)

    def call(self, func: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        """Synchronously execute func with circuit breaker protection."""
        self._before_call()
        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result
        except Exception:
            self._on_failure()
            raise

    async def acall(self, coro_func: Callable[..., Awaitable[T]], *args: Any, **kwargs: Any) -> T:
        """Asynchronously execute coro_func with circuit breaker protection."""
        held_redis_probe = await self._redis_before_acall()
        try:
            self._before_call()
        except Exception:
            if held_redis_probe:
                await self._redis_sync_after(succeeded=False, held_probe=True)
            raise
        try:
            if inspect.iscoroutine(coro_func):
                result = await coro_func
            else:
                result = await coro_func(*args, **kwargs)
            transitioned = self._on_success()
            await self._redis_sync_after(
                succeeded=True,
                held_probe=held_redis_probe,
                transitioned_to_closed=transitioned,
            )
            return result
        except Exception:
            self._on_failure()
            await self._redis_sync_after(succeeded=False, held_probe=held_redis_probe)
            raise

    def reset(self) -> None:
        """Reset the circuit breaker back to initial CLOSED state."""
        with self._lock:
            self._state = CircuitState.CLOSED
            self._failure_count = 0
            self._success_count = 0
            self._last_failure_time = None
            self._half_open_in_flight = False

    @property
    def state(self) -> CircuitState:
        """Return the current circuit state, updating if recovery timeout has elapsed."""
        with self._lock:
            return self._check_and_update_state()

    @property
    def failure_count(self) -> int:
        with self._lock:
            return self._failure_count

    @property
    def success_count(self) -> int:
        with self._lock:
            return self._success_count

    @property
    def last_failure_time(self) -> float | None:
        with self._lock:
            return self._last_failure_time


__all__ = [
    "CircuitBreaker",
    "CircuitBreakerOpenError",
    "CircuitState",
]

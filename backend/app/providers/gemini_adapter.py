"""Google Gemini Central LLM Adapter for EduSense (TASK-M4-01).

Adheres strictly to EduSense Invariant 4:
"Exactly one place calls Google Gemini: the shared LLM & Embedding Adapter (app/providers/).
Routers and worker tasks never call the Gemini SDK directly."

Provides text generation, structured JSON extraction via Pydantic schemas, and multi-turn
chat with automatic circuit breaker protection and exponential backoff retries.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import threading
import time
from collections.abc import Awaitable, Callable, Sequence
from functools import lru_cache
from typing import Any, TypeVar

from google import genai
from google.genai import errors, types
from pydantic import BaseModel
from pydantic_core import PydanticUndefined

from app.core.ai_types import (
    ChatMessage as ChatMessage,
)
from app.core.ai_types import (
    GeminiResponse as GeminiResponse,
)
from app.core.ai_types import (
    sanitize_error_message,
)
from app.core.config import settings
from app.providers.circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerOpenError,
)
from app.providers.failover_orchestrator import FailoverOrchestrator
from app.providers.key_pool import GeminiKeyPoolManager, KeyEntry

logger = logging.getLogger("edusense.providers.gemini")

ModelT = TypeVar("ModelT", bound=BaseModel)
T = TypeVar("T")


# ---------------------------------------------------------------------------
# Domain Exceptions (re-exported from app.core.errors for layering isolation)
# ---------------------------------------------------------------------------

from app.core.errors import (  # noqa: E402
    GeminiAdapterError as GeminiAdapterError,
)
from app.core.errors import (
    GeminiCircuitOpenError as GeminiCircuitOpenError,
)
from app.core.errors import (
    GeminiConfigurationError as GeminiConfigurationError,
)
from app.core.errors import (
    GeminiRateLimitError as GeminiRateLimitError,
)
from app.core.errors import (
    GeminiServiceUnavailableError as GeminiServiceUnavailableError,
)
from app.core.errors import (
    GeminiTimeoutError as GeminiTimeoutError,
)

# ---------------------------------------------------------------------------
# Gemini Adapter Implementation
# ---------------------------------------------------------------------------


class GeminiAdapter:
    """Centralized adapter for Google Gemini LLM API with key pool rotation and stateless fallback."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        client: Any = None,
        circuit_breaker: CircuitBreaker | None = None,
        test_mode: bool = False,
        max_retries: int = 3,
        initial_retry_delay: float = 0.5,
        max_retry_delay: float = 4.0,
        key_pool: GeminiKeyPoolManager | None = None,
        fallback_models: Sequence[str] | None = None,
        client_factory: Callable[[str], Any] | None = None,
        deepseek_adapter: Any = None,
        ollama_adapter: Any = None,
    ) -> None:
        """Initialize the GeminiAdapter.

        Args:
            api_key: Optional Gemini API key override (defaults to settings key pool).
            model: Optional model identifier override (defaults to settings.gemini_model).
            client: Optional pre-configured genai.Client or mock double for testing.
            circuit_breaker: Optional CircuitBreaker instance.
            test_mode: If True, operates in mock mode without calling Google API.
            max_retries: Maximum number of retry attempts for transient errors.
            initial_retry_delay: Initial retry backoff delay in seconds.
            max_retry_delay: Maximum retry backoff delay in seconds.
            key_pool: Optional GeminiKeyPoolManager instance for key rotation and cooldowns.
            fallback_models: Optional ordered sequence of fallback models for 429/503 overload.
            client_factory: Optional callable ``(api_key) -> client`` for creating per-key clients.
        """
        resolved_model = model or settings.gemini_model or "gemini-3.8-flash"
        if not resolved_model or not resolved_model.strip():
            raise GeminiConfigurationError("Gemini model name cannot be empty.")
        self.model = resolved_model.strip()
        self._gemini_model = resolved_model.strip()

        raw_fallbacks = (
            list(fallback_models)
            if fallback_models is not None
            else list(getattr(settings, "gemini_fallback_models", []) or [])
        )
        dedup_fallbacks: list[str] = []
        seen_fb: set[str] = set()
        for fb in raw_fallbacks:
            cleaned_fb = str(fb).strip()
            if cleaned_fb and cleaned_fb not in seen_fb:
                seen_fb.add(cleaned_fb)
                dedup_fallbacks.append(cleaned_fb)
        self._fallback_models: tuple[str, ...] = tuple(dedup_fallbacks)

        self.test_mode = test_mode
        self.max_retries = max(0, max_retries)
        self.initial_retry_delay = max(0.0, initial_retry_delay)
        self.max_retry_delay = max(self.initial_retry_delay, max_retry_delay)

        cb_threshold = int(getattr(settings, "circuit_breaker_failure_threshold", 3))
        cb_recovery = float(getattr(settings, "circuit_breaker_recovery_seconds", 180))
        use_redis_cb = not test_mode and settings.app_env != "test"

        self._circuit_breaker = circuit_breaker or CircuitBreaker(
            failure_threshold=cb_threshold,
            recovery_timeout=cb_recovery,
            half_open_success_threshold=1,
            name="gemini",
            use_redis=use_redis_cb,
        )
        self._deepseek_cb = CircuitBreaker(
            failure_threshold=cb_threshold,
            recovery_timeout=cb_recovery,
            half_open_success_threshold=1,
            name="deepseek",
            use_redis=use_redis_cb,
        )
        self._ollama_cb = CircuitBreaker(
            failure_threshold=cb_threshold,
            recovery_timeout=min(60.0, cb_recovery),
            half_open_success_threshold=1,
            name="ollama",
            use_redis=use_redis_cb,
        )
        self._failover = FailoverOrchestrator(
            deepseek_cb=self._deepseek_cb,
            gemini_cb=None,  # GeminiAdapter._execute_with_retry_* already guards with self._circuit_breaker
            ollama_cb=self._ollama_cb,
        )
        self._injected_failover_adapters = bool(
            deepseek_adapter is not None or ollama_adapter is not None
        )
        self._deepseek_adapter: Any = deepseek_adapter
        self._ollama_adapter: Any = ollama_adapter

        self._client_factory = client_factory
        self._clients_by_key_id: dict[str, Any] = {}
        self._clients_lock = threading.Lock()
        self._key_pool: GeminiKeyPoolManager | None = None
        self._explicit_gemini_override = bool(
            client is not None
            or key_pool is not None
            or (api_key is not None and api_key.strip())
        )

        if client is not None:
            self._client: Any = client
            self._key_pool = key_pool
        elif self.test_mode:
            self._client = None
            logger.info("GeminiAdapter initialized in mock/test mode.")
        else:
            if key_pool is not None:
                self._key_pool = key_pool
            elif api_key is not None and api_key.strip():
                self._key_pool = GeminiKeyPoolManager(api_keys=[api_key.strip()])
            else:
                configured_keys = list(getattr(settings, "gemini_api_keys", []) or [])
                single_key = getattr(settings, "gemini_api_key", None)
                if single_key and str(single_key).strip():
                    cleaned_single = str(single_key).strip()
                    if cleaned_single not in configured_keys:
                        configured_keys.append(cleaned_single)
                self._key_pool = GeminiKeyPoolManager(api_keys=configured_keys)

            if self._key_pool.is_empty:
                self._key_pool = None
                self._client = None
                if (
                    not self._is_deepseek_configured_primary()
                    and not self._get_ollama_adapter()
                    and not self._injected_failover_adapters
                ):
                    self.test_mode = True
                    logger.info("GeminiAdapter initialized in mock/test mode.")
            else:
                self._client = self._get_or_create_client(self._key_pool.entries[0])

        if model is None and self._get_deepseek_primary() is not None:
            self.model = (getattr(settings, "deepseek_model", None) or "deepseek-chat").strip()

    @property
    def circuit_breaker(self) -> CircuitBreaker:
        """Access the underlying CircuitBreaker instance."""
        return self._circuit_breaker

    @property
    def key_pool(self) -> GeminiKeyPoolManager | None:
        """Access the configured GeminiKeyPoolManager, if active."""
        return self._key_pool

    @property
    def fallback_models(self) -> tuple[str, ...]:
        """Return configured stateless model fallback chain."""
        return self._fallback_models

    def _create_client_for_key(self, api_key: str) -> Any:
        """Instantiate a Google GenAI client for an individual API key."""
        if self._client_factory is not None:
            return self._client_factory(api_key)
        cloud_timeout_ms = int(
            max(1.0, float(getattr(settings, "cloud_llm_timeout_seconds", 20.0))) * 1000
        )
        return genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=cloud_timeout_ms,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )

    def _get_or_create_client(self, entry: KeyEntry) -> Any:
        """Return cached client for key_id, creating it lazily under a thread lock."""
        with self._clients_lock:
            existing = self._clients_by_key_id.get(entry.key_id)
            if existing is not None:
                return existing
            created = self._create_client_for_key(entry.api_key)
            self._clients_by_key_id[entry.key_id] = created
            return created

    def _build_model_chain(self, primary_model: str | None = None) -> list[str]:
        """Return deduplicated ordered Gemini model list (never sends a DeepSeek model name to Gemini)."""
        candidate = (primary_model or self.model).strip()
        if primary_model is None and "deepseek" in candidate.lower():
            candidate = self._gemini_model
        base_model = candidate
        chain = [base_model]
        for fb in self._fallback_models:
            if fb != base_model and fb not in chain:
                chain.append(fb)
        return chain

    # -----------------------------------------------------------------------
    # Exception Mapping & Retry Helpers
    # -----------------------------------------------------------------------

    def _map_exception(self, exc: Exception) -> Exception:
        """Map external SDK or system exceptions to GeminiAdapter domain exceptions."""
        if isinstance(exc, GeminiAdapterError):
            return exc

        if isinstance(exc, CircuitBreakerOpenError):
            return GeminiCircuitOpenError(str(exc), retry_after=exc.retry_after)

        if isinstance(exc, (TimeoutError, asyncio.TimeoutError)):
            return GeminiTimeoutError(f"Gemini request timed out: {exc}")

        if isinstance(exc, errors.APIError):
            code = getattr(exc, "code", None)
            message = sanitize_error_message(str(getattr(exc, "message", str(exc))), max_length=1000) or ""
            raw_str = str(exc)
            if code == 429 or "RESOURCE_EXHAUSTED" in raw_str or "429" in raw_str:
                return GeminiRateLimitError(f"Gemini rate limit exceeded (HTTP 429): {message}")
            if code == 503 or "503" in raw_str or "UNAVAILABLE" in raw_str.upper():
                return GeminiServiceUnavailableError(
                    f"Gemini server unavailable (HTTP {code or 503}): {message}"
                )
            if code in (500, 502, 504):
                return GeminiAdapterError(f"Gemini server error (HTTP {code}): {message}")
            return GeminiAdapterError(f"Gemini API error (HTTP {code}): {message}")

        safe_exc = sanitize_error_message(str(exc), max_length=1000) or str(exc)
        msg = safe_exc.lower()
        if any(k in msg for k in ("timed out", "timeout")):
            return GeminiTimeoutError(f"Gemini request timed out: {safe_exc}")
        if any(k in msg for k in ("rate limit", "quota", "resource_exhausted", "429")):
            return GeminiRateLimitError(f"Gemini rate limit exceeded: {safe_exc}")
        if any(k in msg for k in ("503", "service unavailable", "overloaded", "unavailable")):
            return GeminiServiceUnavailableError(f"Gemini server unavailable: {safe_exc}")

        return GeminiAdapterError(f"Gemini call failed: {safe_exc}")

    def _is_transient_error(self, exc: Exception) -> bool:
        """Determine if an exception represents a transient failure eligible for retry."""
        if isinstance(exc, (GeminiRateLimitError, GeminiTimeoutError, GeminiServiceUnavailableError)):
            return True
        if isinstance(exc, errors.APIError):
            code = getattr(exc, "code", None)
            if code in (429, 502, 503, 504):
                return True
        msg = str(exc).lower()
        return any(
            k in msg
            for k in (
                "429",
                "502",
                "503",
                "504",
                "resource_exhausted",
                "unavailable",
                "overloaded",
                "timed out",
                "timeout",
            )
        )

    def _is_model_fallback_error(self, exc: Exception) -> bool:
        """Determine if an error (429 rate limit or 503 overload) qualifies for key/model fallback."""
        if isinstance(exc, (GeminiRateLimitError, GeminiServiceUnavailableError)):
            return True
        msg = str(exc).lower()
        return any(
            k in msg
            for k in ("429", "503", "resource_exhausted", "unavailable", "overloaded", "rate limit")
        )

    def _retry_single_client_sync(self, operation: Callable[[], T]) -> T:
        """Execute a sync single-client operation with exponential backoff retries."""
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                return operation()
            except Exception as exc:
                mapped_exc = self._map_exception(exc)
                last_exc = mapped_exc
                if attempt < self.max_retries and self._is_transient_error(mapped_exc):
                    delay = min(self.initial_retry_delay * (2**attempt), self.max_retry_delay)
                    logger.warning(
                        "Gemini transient failure on attempt %d/%d (%s). Retrying in %.2fs...",
                        attempt + 1,
                        self.max_retries,
                        sanitize_error_message(str(mapped_exc)),
                        delay,
                    )
                    time.sleep(delay)
                    continue
                raise mapped_exc from exc

        if last_exc is not None:
            raise last_exc
        raise GeminiAdapterError("Operation failed with unknown error.")

    async def _retry_single_client_async(self, coro_func: Callable[[], Awaitable[T]]) -> T:
        """Execute an async single-client operation with exponential backoff retries."""
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                return await coro_func()
            except Exception as exc:
                mapped_exc = self._map_exception(exc)
                last_exc = mapped_exc
                if attempt < self.max_retries and self._is_transient_error(mapped_exc):
                    delay = min(self.initial_retry_delay * (2**attempt), self.max_retry_delay)
                    logger.warning(
                        "Gemini async transient failure on attempt %d/%d (%s). Retrying in %.2fs...",
                        attempt + 1,
                        self.max_retries,
                        sanitize_error_message(str(mapped_exc)),
                        delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                raise mapped_exc from exc

        if last_exc is not None:
            raise last_exc
        raise GeminiAdapterError("Async operation failed with unknown error.")

    def _execute_key_attempt_sync(
        self,
        client: Any,
        entry: KeyEntry,
        active_model: str,
        operation: Callable[[Any, str], T],
        allow_overload_retry: bool,
    ) -> T:
        """Execute one key attempt synchronously, retrying non-429 transient errors."""
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                return operation(client, active_model)
            except Exception as exc:
                mapped_exc = self._map_exception(exc)
                last_exc = mapped_exc
                if isinstance(mapped_exc, GeminiRateLimitError):
                    raise mapped_exc from exc
                if self._is_model_fallback_error(mapped_exc) and not allow_overload_retry:
                    raise mapped_exc from exc
                if attempt < self.max_retries and self._is_transient_error(mapped_exc):
                    delay = min(self.initial_retry_delay * (2**attempt), self.max_retry_delay)
                    logger.warning(
                        "Gemini transient failure for key_id=%s model=%s attempt %d/%d (%s). Retrying in %.2fs...",
                        entry.key_id,
                        active_model,
                        attempt + 1,
                        self.max_retries,
                        sanitize_error_message(str(mapped_exc)),
                        delay,
                    )
                    time.sleep(delay)
                    continue
                raise mapped_exc from exc

        if last_exc is not None:
            raise last_exc
        raise GeminiAdapterError("Key attempt failed with unknown error.")

    async def _execute_key_attempt_async(
        self,
        client: Any,
        entry: KeyEntry,
        active_model: str,
        operation: Callable[[Any, str], Awaitable[T]],
        allow_overload_retry: bool,
    ) -> T:
        """Execute one key attempt asynchronously, retrying non-429 transient errors."""
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                return await operation(client, active_model)
            except Exception as exc:
                mapped_exc = self._map_exception(exc)
                last_exc = mapped_exc
                if isinstance(mapped_exc, GeminiRateLimitError):
                    raise mapped_exc from exc
                if self._is_model_fallback_error(mapped_exc) and not allow_overload_retry:
                    raise mapped_exc from exc
                if attempt < self.max_retries and self._is_transient_error(mapped_exc):
                    delay = min(self.initial_retry_delay * (2**attempt), self.max_retry_delay)
                    logger.warning(
                        "Gemini async transient failure for key_id=%s model=%s attempt %d/%d (%s). Retrying in "
                        "%.2fs...",
                        entry.key_id,
                        active_model,
                        attempt + 1,
                        self.max_retries,
                        sanitize_error_message(str(mapped_exc)),
                        delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                raise mapped_exc from exc

        if last_exc is not None:
            raise last_exc
        raise GeminiAdapterError("Async key attempt failed with unknown error.")

    def _execute_with_retry_sync(self, operation: Callable[[Any, str], T]) -> T:
        """Execute sync operation with circuit breaker, key pool rotation, and stateless fallback."""

        def _run() -> T:
            model_chain = self._build_model_chain()
            last_exc: Exception | None = None

            if self._key_pool is None:
                for model_idx, active_model in enumerate(model_chain):
                    try:
                        def _single_op(m: str = active_model) -> T:
                            return operation(self._client, m)

                        return self._retry_single_client_sync(_single_op)
                    except GeminiAdapterError as exc:
                        last_exc = exc
                        has_next_model = model_idx + 1 < len(model_chain)
                        if has_next_model and self._is_model_fallback_error(exc):
                            logger.warning(
                                "Model %s exhausted on single client (%s); falling back statelessly to %s.",
                                active_model,
                                sanitize_error_message(str(exc)),
                                model_chain[model_idx + 1],
                            )
                            continue
                        raise
                if last_exc is not None:
                    raise last_exc
                raise GeminiAdapterError("Operation failed with unknown error.")

            for model_idx, active_model in enumerate(model_chain):
                is_fallback_model = model_idx > 0
                has_next_model = model_idx + 1 < len(model_chain)
                candidates = self._key_pool.get_ordered_candidates(
                    allow_cooldown_fallback=is_fallback_model
                )
                if not candidates:
                    if has_next_model:
                        logger.warning(
                            "All API keys in pool are in cooldown for model=%s; falling back statelessly to %s.",
                            active_model,
                            model_chain[model_idx + 1],
                        )
                        continue
                    raise GeminiRateLimitError(
                        "All Gemini API keys in the pool are currently in cooldown."
                    )

                model_exhausted_by_overload = False
                for key_idx, entry in enumerate(candidates):
                    client = self._get_or_create_client(entry)
                    allow_overload_retry = (
                        len(candidates) == 1 and not has_next_model
                    )
                    try:
                        return self._execute_key_attempt_sync(
                            client, entry, active_model, operation, allow_overload_retry
                        )
                    except GeminiRateLimitError as exc:
                        last_exc = exc
                        self._key_pool.mark_cooldown(entry.key_id)
                        model_exhausted_by_overload = True
                        if key_idx + 1 < len(candidates):
                            logger.warning(
                                "Gemini rate limit (429) for key_id=%s on model=%s; rotating to next key.",
                                entry.key_id,
                                active_model,
                            )
                        continue
                    except GeminiAdapterError as exc:
                        last_exc = exc
                        if self._is_model_fallback_error(exc):
                            model_exhausted_by_overload = True
                            if key_idx + 1 < len(candidates):
                                logger.warning(
                                    "Gemini overload for key_id=%s on model=%s (%s); rotating to next key.",
                                    entry.key_id,
                                    active_model,
                                    sanitize_error_message(str(exc)),
                                )
                            continue
                        raise

                if model_exhausted_by_overload and has_next_model:
                    logger.warning(
                        "All %d candidate key(s) failed with 429/503 on model=%s; falling back statelessly to %s.",
                        len(candidates),
                        active_model,
                        model_chain[model_idx + 1],
                    )
                    continue
                if last_exc is not None:
                    raise last_exc

            if last_exc is not None:
                raise last_exc
            raise GeminiAdapterError("Operation failed across all keys and fallback models.")

        try:
            return self._circuit_breaker.call(_run)
        except CircuitBreakerOpenError as exc:
            raise GeminiCircuitOpenError(str(exc), retry_after=exc.retry_after) from exc

    async def _execute_with_retry_async(self, operation: Callable[[Any, str], Awaitable[T]]) -> T:
        """Execute async operation with circuit breaker, key pool rotation, and stateless fallback."""

        async def _run() -> T:
            model_chain = self._build_model_chain()
            last_exc: Exception | None = None

            if self._key_pool is None:
                for model_idx, active_model in enumerate(model_chain):
                    try:
                        def _single_async_op(m: str = active_model) -> Awaitable[T]:
                            return operation(self._client, m)

                        return await self._retry_single_client_async(_single_async_op)
                    except GeminiAdapterError as exc:
                        last_exc = exc
                        has_next_model = model_idx + 1 < len(model_chain)
                        if has_next_model and self._is_model_fallback_error(exc):
                            logger.warning(
                                "Model %s exhausted on single client (%s); falling back statelessly to %s.",
                                active_model,
                                sanitize_error_message(str(exc)),
                                model_chain[model_idx + 1],
                            )
                            continue
                        raise
                if last_exc is not None:
                    raise last_exc
                raise GeminiAdapterError("Async operation failed with unknown error.")

            for model_idx, active_model in enumerate(model_chain):
                is_fallback_model = model_idx > 0
                has_next_model = model_idx + 1 < len(model_chain)
                candidates = await self._key_pool.aget_ordered_candidates(
                    allow_cooldown_fallback=is_fallback_model
                )
                if not candidates:
                    if has_next_model:
                        logger.warning(
                            "All API keys in pool are in cooldown for model=%s; falling back statelessly to %s.",
                            active_model,
                            model_chain[model_idx + 1],
                        )
                        continue
                    raise GeminiRateLimitError(
                        "All Gemini API keys in the pool are currently in cooldown."
                    )

                model_exhausted_by_overload = False
                for key_idx, entry in enumerate(candidates):
                    client = self._get_or_create_client(entry)
                    allow_overload_retry = (
                        len(candidates) == 1 and not has_next_model
                    )
                    try:
                        return await self._execute_key_attempt_async(
                            client, entry, active_model, operation, allow_overload_retry
                        )
                    except GeminiRateLimitError as exc:
                        last_exc = exc
                        await self._key_pool.amark_cooldown(entry.key_id)
                        model_exhausted_by_overload = True
                        if key_idx + 1 < len(candidates):
                            logger.warning(
                                "Gemini rate limit (429) for key_id=%s on model=%s; rotating to next key.",
                                entry.key_id,
                                active_model,
                            )
                        continue
                    except GeminiAdapterError as exc:
                        last_exc = exc
                        if self._is_model_fallback_error(exc):
                            model_exhausted_by_overload = True
                            if key_idx + 1 < len(candidates):
                                logger.warning(
                                    "Gemini overload for key_id=%s on model=%s (%s); rotating to next key.",
                                    entry.key_id,
                                    active_model,
                                    sanitize_error_message(str(exc)),
                                )
                            continue
                        raise

                if model_exhausted_by_overload and has_next_model:
                    logger.warning(
                        "All %d candidate key(s) failed with 429/503 on model=%s; falling back statelessly to %s.",
                        len(candidates),
                        active_model,
                        model_chain[model_idx + 1],
                    )
                    continue
                if last_exc is not None:
                    raise last_exc

            if last_exc is not None:
                raise last_exc
            raise GeminiAdapterError("Async operation failed across all keys and fallback models.")

        try:
            return await self._circuit_breaker.acall(_run)
        except CircuitBreakerOpenError as exc:
            raise GeminiCircuitOpenError(str(exc), retry_after=exc.retry_after) from exc

    # -----------------------------------------------------------------------
    # Response Parsing & Mock Generators
    # -----------------------------------------------------------------------

    def _get_or_init_deepseek(self) -> Any | None:
        """Return cached singleton DeepSeekAdapter if configured (Audit #3)."""
        if self._deepseek_adapter is not None:
            return self._deepseek_adapter if self._deepseek_adapter.is_configured else None
        if self.test_mode:
            return None
        from app.providers.deepseek_adapter import DeepSeekAdapter

        self._deepseek_adapter = DeepSeekAdapter()
        return self._deepseek_adapter if self._deepseek_adapter.is_configured else None

    def _get_ollama_adapter(self) -> Any | None:
        """Return cached singleton OllamaAdapter if enabled/configured (Audit #3)."""
        if self._ollama_adapter is not None:
            return self._ollama_adapter if self._ollama_adapter.is_configured else None
        if self.test_mode:
            return None
        from app.providers.ollama_adapter import OllamaAdapter

        self._ollama_adapter = OllamaAdapter()
        return self._ollama_adapter if self._ollama_adapter.is_configured else None

    def _has_gemini_configured(self) -> bool:
        return bool(self._client is not None or (self._key_pool is not None and not self._key_pool.is_empty))

    @staticmethod
    def _primary_provider_name() -> str:
        return str(getattr(settings, "llm_primary_provider", "deepseek") or "deepseek").strip().lower()

    def _is_deepseek_configured_primary(self) -> bool:
        """Return True when DeepSeek is configured as the primary LLM generation provider."""
        if self.test_mode or self._explicit_gemini_override:
            return False
        if self._primary_provider_name() != "deepseek":
            return False
        return self._get_or_init_deepseek() is not None

    def _get_deepseek_primary(self) -> Any | None:
        """Return cached DeepSeekAdapter when configured as primary generation provider."""
        if not self._is_deepseek_configured_primary():
            return None
        return self._get_or_init_deepseek()

    @staticmethod
    def _map_deepseek_error(exc: Exception) -> GeminiAdapterError:
        """Translate DeepSeekAdapterError / ValidationError into GeminiAdapterError hierarchy."""
        from app.providers.deepseek_adapter import DeepSeekAdapterError

        if isinstance(exc, DeepSeekAdapterError):
            if exc.is_timeout:
                return GeminiTimeoutError(sanitize_error_message(str(exc)) or "DeepSeek timed out.")
            if exc.status_code == 429:
                return GeminiRateLimitError(
                    sanitize_error_message(str(exc)) or "DeepSeek rate limit exceeded."
                )
            if exc.status_code in (500, 502, 503, 504):
                return GeminiServiceUnavailableError(
                    sanitize_error_message(str(exc)) or "DeepSeek server unavailable."
                )
            return GeminiAdapterError(sanitize_error_message(str(exc)) or "DeepSeek call failed.")
        return GeminiAdapterError(
            f"DeepSeek structured validation failed: {sanitize_error_message(str(exc))}"
        )

    def _get_deepseek_fallback(self) -> Any | None:
        """Return cached DeepSeekAdapter when secondary AI fallback is available."""
        return self._get_or_init_deepseek()

    def _extract_response(self, response: Any, model_name: str | None = None) -> GeminiResponse:
        """Extract text, tokens, and finish reason from Gemini API response object."""
        text = ""
        if hasattr(response, "text") and response.text is not None:
            text = response.text
        elif hasattr(response, "candidates") and response.candidates:
            c = response.candidates[0]
            if hasattr(c, "content") and hasattr(c.content, "parts") and c.content.parts:
                text = "".join(
                    getattr(p, "text", "") for p in c.content.parts if getattr(p, "text", None)
                )
        elif isinstance(response, dict):
            text = response.get("text", "")

        prompt_tokens = 0
        completion_tokens = 0
        total_tokens = 0

        if hasattr(response, "usage_metadata") and response.usage_metadata is not None:
            u = response.usage_metadata
            prompt_tokens = getattr(u, "prompt_token_count", 0) or 0
            raw_candidates = getattr(u, "candidates_token_count", 0) or 0
            thoughts_tokens = getattr(u, "thoughts_token_count", 0) or 0
            raw_total = getattr(u, "total_token_count", 0) or 0
            completion_tokens = max(
                raw_candidates + thoughts_tokens,
                raw_total - prompt_tokens if raw_total >= prompt_tokens else raw_candidates,
            )
            total_tokens = prompt_tokens + completion_tokens
        elif isinstance(response, dict) and "usage_metadata" in response:
            u = response["usage_metadata"]
            if isinstance(u, dict):
                prompt_tokens = u.get("prompt_token_count", 0) or 0
                raw_candidates = u.get("candidates_token_count", 0) or 0
                thoughts_tokens = u.get("thoughts_token_count", 0) or 0
                raw_total = u.get("total_token_count", 0) or 0
                completion_tokens = max(
                    raw_candidates + thoughts_tokens,
                    raw_total - prompt_tokens if raw_total >= prompt_tokens else raw_candidates,
                )
                total_tokens = prompt_tokens + completion_tokens

        finish_reason: str | None = None
        if hasattr(response, "candidates") and response.candidates:
            c = response.candidates[0]
            fr = getattr(c, "finish_reason", None)
            if fr is not None:
                finish_reason = getattr(fr, "name", str(fr))
        elif isinstance(response, dict) and "finish_reason" in response:
            finish_reason = response["finish_reason"]

        resolved_model = model_name or self.model
        from app.providers.usage_logger import record_last_llm_usage

        record_last_llm_usage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            model_name=resolved_model,
            provider_used="google",
        )
        return GeminiResponse(
            text=text,
            model=resolved_model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            finish_reason=finish_reason,
        )

    def _parse_structured_response(
        self,
        response: Any,
        response_schema: type[ModelT],
        model_name: str | None = None,
    ) -> ModelT:
        """Parse structured response using SDK parsed attribute or Pydantic JSON parsing."""
        # Record real Gemini token usage for structured calls too (BS-02)
        u = (
            getattr(response, "usage_metadata", None)
            if not isinstance(response, dict)
            else response.get("usage_metadata")
        )
        if u is not None:
            if isinstance(u, dict):
                p_tok = int(u.get("prompt_token_count", 0) or 0)
                c_raw = int(u.get("candidates_token_count", 0) or 0)
                t_raw = int(u.get("thoughts_token_count", 0) or 0)
                tot_raw = int(u.get("total_token_count", 0) or 0)
            else:
                p_tok = int(getattr(u, "prompt_token_count", 0) or 0)
                c_raw = int(getattr(u, "candidates_token_count", 0) or 0)
                t_raw = int(getattr(u, "thoughts_token_count", 0) or 0)
                tot_raw = int(getattr(u, "total_token_count", 0) or 0)
            c_tok = max(c_raw + t_raw, tot_raw - p_tok if tot_raw >= p_tok else c_raw)
            from app.providers.usage_logger import record_last_llm_usage

            record_last_llm_usage(
                prompt_tokens=p_tok,
                completion_tokens=c_tok,
                total_tokens=p_tok + c_tok,
                model_name=model_name or self.model,
                provider_used="google",
            )

        if hasattr(response, "parsed") and response.parsed is not None:
            if isinstance(response.parsed, response_schema):
                return response.parsed
            if isinstance(response.parsed, dict):
                return response_schema.model_validate(response.parsed)

        text = ""
        if hasattr(response, "text") and response.text is not None:
            text = response.text
        elif hasattr(response, "candidates") and response.candidates:
            c = response.candidates[0]
            if hasattr(c, "content") and hasattr(c.content, "parts") and c.content.parts:
                text = "".join(
                    getattr(p, "text", "") for p in c.content.parts if getattr(p, "text", None)
                )
        elif isinstance(response, dict) and "text" in response:
            text = response["text"]

        if not text or not text.strip():
            raise GeminiAdapterError("Gemini returned empty text for structured response.")

        clean_text = text.strip()
        if clean_text.startswith("```json"):
            clean_text = clean_text[7:]
        elif clean_text.startswith("```"):
            clean_text = clean_text[3:]
        clean_text = clean_text.removesuffix("```")
        clean_text = clean_text.strip()

        try:
            return response_schema.model_validate_json(clean_text)
        except Exception:
            from app.core.prompts import sanitize_json_latex_escapes

            try:
                fixed_text = sanitize_json_latex_escapes(clean_text)
                return response_schema.model_validate_json(fixed_text)
            except Exception as exc:
                # Audit #15: never log raw LLM response text in plain form
                logger.error(
                    "Failed to parse structured output with schema %s (len=%d): %s",
                    response_schema.__name__,
                    len(clean_text),
                    sanitize_error_message(str(exc)),
                )
                raise GeminiAdapterError(
                    f"Failed to validate response against schema {response_schema.__name__}: {exc}"
                ) from exc

    def _mock_text_response(self, prompt: str) -> GeminiResponse:
        """Generate deterministic mock text response for test mode."""
        clean = prompt.strip() or "Empty prompt"
        snippet = clean[:60].replace("\n", " ")
        text = f"[Mock Gemini] Response for: {snippet}"
        prompt_tokens = max(1, len(clean.split()))
        completion_tokens = max(1, len(text.split()))
        total_tokens = prompt_tokens + completion_tokens
        return GeminiResponse(
            text=text,
            model=self.model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            finish_reason="STOP",
        )

    def _mock_chat_response(self, messages: list[ChatMessage]) -> GeminiResponse:
        """Generate deterministic mock chat response for test mode."""
        last_msg = messages[-1].content if messages else "Hello"
        snippet = last_msg[:60].replace("\n", " ")
        text = f"[Mock Gemini Chat] Response to: {snippet}"
        prompt_tokens = sum(max(1, len(m.content.split())) for m in messages) or 1
        completion_tokens = max(1, len(text.split()))
        total_tokens = prompt_tokens + completion_tokens
        return GeminiResponse(
            text=text,
            model=self.model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            finish_reason="STOP",
        )

    def _mock_structured_response(
        self,
        schema: type[ModelT],
        prompt: str = "",
        system_instruction: str | None = None,
    ) -> ModelT:
        """Generate deterministic mock Pydantic model instance for test mode."""
        import re
        import types as py_types
        import typing

        schema_name = getattr(schema, "__name__", "")
        if schema_name == "EssayGradingResult" and not self.test_mode:
            max_pts = 10.0
            if system_instruction:
                m = re.search(r"maximum score for this essay question is\s+([\d\.]+)", system_instruction)
                if m:
                    try:
                        max_pts = float(m.group(1))
                    except ValueError:
                        max_pts = 10.0
            c1_max = round(max_pts * 0.5, 2)
            c2_max = round(max_pts * 0.3, 2)
            c3_max = round(max_pts - c1_max - c2_max, 2)
            c1_aw = round(c1_max * 0.7, 2)
            c2_aw = round(c2_max * 0.7, 2)
            c3_aw = round(c3_max * 0.7, 2)
            total_aw = round(c1_aw + c2_aw + c3_aw, 2)
            return schema.model_validate(
                {
                    "score": total_aw,
                    "max_score": max_pts,
                    "feedback": (
                        "Hệ thống đã ghi nhận câu trả lời tự luận của bạn. "
                        "Hãy đối chiếu với đáp án mẫu để bổ sung đầy đủ các luận điểm và dẫn chứng."
                    ),
                    "rationale": (
                        "Đánh giá dự phòng dựa trên mức độ hoàn thành câu trả lời so với thang điểm tiêu chí."
                    ),
                    "rubric_breakdown": [
                        {
                            "criterion_name": "Độ chính xác nội dung (Content Accuracy)",
                            "max_points": c1_max,
                            "awarded_points": c1_aw,
                            "comment": "Cần đối chiếu các khái niệm cốt lõi với đáp án tham khảo.",
                        },
                        {
                            "criterion_name": "Độ đầy đủ (Completeness)",
                            "max_points": c2_max,
                            "awarded_points": c2_aw,
                            "comment": "Cần trình bày đầy đủ các ý chính theo yêu cầu câu hỏi.",
                        },
                        {
                            "criterion_name": "Bố cục & Lập luận (Structure)",
                            "max_points": c3_max,
                            "awarded_points": c3_aw,
                            "comment": "Trình bày rõ ràng, mạch lạc.",
                        },
                    ],
                }
            )

        def _mock_val(ann: Any, field_name: str) -> Any:
            origin = getattr(ann, "__origin__", None)
            args = getattr(ann, "__args__", ())

            # Handle Optional / Union
            if origin in (typing.Union, py_types.UnionType):
                non_none = [a for a in args if a is not type(None)]
                if non_none:
                    return _mock_val(non_none[0], field_name)
                return None

            if ann is str or ann == "str":
                return f"mock_{field_name}"
            if ann is int or ann == "int":
                return 42
            if ann is float or ann == "float":
                return 1.0
            if ann is bool or ann == "bool":
                return True

            if origin is list or ann is list:
                sub = args[0] if args else str
                return [_mock_val(sub, f"{field_name}_item")]

            if isinstance(ann, type) and issubclass(ann, BaseModel):
                sub_data: dict[str, Any] = {}
                for sub_name, sub_f in ann.model_fields.items():
                    if sub_f.default is not PydanticUndefined and sub_f.default is not None:
                        sub_data[sub_name] = sub_f.default
                    elif sub_f.default_factory is not None:
                        sub_data[sub_name] = sub_f.default_factory()  # type: ignore[call-arg]
                    else:
                        sub_data[sub_name] = _mock_val(sub_f.annotation, sub_name)
                return ann.model_validate(sub_data)

            return f"mock_{field_name}"

        data: dict[str, Any] = {}
        for name, field in schema.model_fields.items():
            if field.default is not PydanticUndefined and field.default is not None:
                data[name] = field.default
            elif field.default_factory is not None:
                data[name] = field.default_factory()  # type: ignore[call-arg]
            else:
                data[name] = _mock_val(field.annotation, name)

        return schema.model_validate(data)

    def _format_chat_contents(
        self, messages: list[ChatMessage], system_instruction: str | None = None
    ) -> tuple[list[types.Content], str | None]:
        """Convert list of ChatMessage objects to Gemini SDK types.Content objects."""
        if not messages:
            raise GeminiAdapterError("Chat messages list cannot be empty.")

        contents: list[types.Content] = []
        sys_instructions: list[str] = []
        if system_instruction:
            sys_instructions.append(system_instruction)

        for msg in messages:
            if msg.role == "system":
                sys_instructions.append(msg.content)
            else:
                role = "user" if msg.role not in ("user", "model") else msg.role
                contents.append(
                    types.Content(
                        role=role,
                        parts=[types.Part.from_text(text=msg.content)],
                    )
                )

        combined_sys = "\n\n".join(sys_instructions) if sys_instructions else None

        if not contents:
            contents = [types.Content(role="user", parts=[types.Part.from_text(text="Hello")])]

        return contents, combined_sys

    async def _acall_generate_content(
        self,
        client: Any,
        model_name: str,
        contents: Any,
        config: types.GenerateContentConfig | None = None,
    ) -> Any:
        """Invoke generate_content asynchronously via aio.models or sync client fallback."""
        cloud_timeout = max(1.0, float(getattr(settings, "cloud_llm_timeout_seconds", 20.0)))
        if hasattr(client, "aio") and hasattr(client.aio, "models"):
            res = client.aio.models.generate_content(
                model=model_name,
                contents=contents,
                config=config,
            )
            return await asyncio.wait_for(res, timeout=cloud_timeout) if inspect.isawaitable(res) else res

        if inspect.iscoroutinefunction(getattr(client.models, "generate_content", None)):
            return await asyncio.wait_for(
                client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=config,
                ),
                timeout=cloud_timeout,
            )

        res = await asyncio.wait_for(
            asyncio.to_thread(
                client.models.generate_content,
                model=model_name,
                contents=contents,
                config=config,
            ),
            timeout=cloud_timeout,
        )
        return await res if inspect.isawaitable(res) else res

    def _use_direct_gemini_only(self, route_to_ollama: bool) -> bool:
        """Preserve direct Gemini behavior for unit tests injecting a mock client/key_pool."""
        return bool(
            self._explicit_gemini_override
            and not route_to_ollama
            and not self._injected_failover_adapters
        )

    # -----------------------------------------------------------------------
    # Public Generation API
    # -----------------------------------------------------------------------

    def generate_text(
        self,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 0.7,
        max_output_tokens: int | None = None,
        *,
        route_to_ollama: bool = False,
        fallback_reason: str = "none",
    ) -> GeminiResponse:
        """Synchronously generate text across 3-tier failover (Cloud -> Cloud -> Ollama -> Tier 4)."""
        if not prompt or not prompt.strip():
            raise GeminiAdapterError("Prompt cannot be empty.")
        if temperature < 0.0 or temperature > 2.0:
            raise GeminiConfigurationError("Temperature must be between 0.0 and 2.0.")

        if self.test_mode and self._client is None and self._key_pool is None and not self._injected_failover_adapters:
            return self._mock_text_response(prompt)

        config = types.GenerateContentConfig(
            temperature=temperature,
            system_instruction=system_instruction,
            max_output_tokens=max_output_tokens,
        )

        def _gemini_op() -> GeminiResponse:
            def _call(client: Any, active_model: str) -> GeminiResponse:
                res = client.models.generate_content(
                    model=active_model,
                    contents=prompt,
                    config=config,
                )
                return self._extract_response(res, model_name=active_model)

            return self._execute_with_retry_sync(_call)

        if self._use_direct_gemini_only(route_to_ollama):
            return _gemini_op()

        ds = self._get_or_init_deepseek()
        ol = self._get_ollama_adapter()
        return self._failover.execute_sync(
            primary_provider=self._primary_provider_name(),
            deepseek_call=(
                (lambda: ds.generate_text(
                    prompt=prompt,
                    system_instruction=system_instruction,
                    temperature=temperature,
                    max_output_tokens=max_output_tokens,
                ))
                if ds is not None
                else None
            ),
            gemini_call=_gemini_op if self._has_gemini_configured() else None,
            ollama_call=(
                (lambda reason: ol.generate_text(
                    prompt=prompt,
                    system_instruction=system_instruction,
                    temperature=temperature,
                    max_output_tokens=max_output_tokens,
                    fallback_reason=reason,
                ))
                if ol is not None
                else None
            ),
            route_to_ollama=route_to_ollama,
            fallback_reason=fallback_reason,
        )

    async def agenerate_text(
        self,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 0.7,
        max_output_tokens: int | None = None,
        *,
        route_to_ollama: bool = False,
        fallback_reason: str = "none",
    ) -> GeminiResponse:
        """Asynchronously generate text across 3-tier failover (Cloud -> Cloud -> Ollama -> Tier 4)."""
        if not prompt or not prompt.strip():
            raise GeminiAdapterError("Prompt cannot be empty.")
        if temperature < 0.0 or temperature > 2.0:
            raise GeminiConfigurationError("Temperature must be between 0.0 and 2.0.")

        if self.test_mode and self._client is None and self._key_pool is None and not self._injected_failover_adapters:
            return self._mock_text_response(prompt)

        config = types.GenerateContentConfig(
            temperature=temperature,
            system_instruction=system_instruction,
            max_output_tokens=max_output_tokens,
        )

        async def _gemini_op() -> GeminiResponse:
            async def _call(client: Any, active_model: str) -> GeminiResponse:
                response = await self._acall_generate_content(client, active_model, prompt, config)
                return self._extract_response(response, model_name=active_model)

            return await self._execute_with_retry_async(_call)

        t0 = time.monotonic()
        if self._use_direct_gemini_only(route_to_ollama):
            result = await _gemini_op()
        else:
            ds = self._get_or_init_deepseek()
            ol = self._get_ollama_adapter()
            result = await self._failover.aexecute(
                primary_provider=self._primary_provider_name(),
                deepseek_call=(
                    (lambda: ds.agenerate_text(
                        prompt=prompt,
                        system_instruction=system_instruction,
                        temperature=temperature,
                        max_output_tokens=max_output_tokens,
                    ))
                    if ds is not None
                    else None
                ),
                gemini_call=_gemini_op if self._has_gemini_configured() else None,
                ollama_call=(
                    (lambda reason: ol.agenerate_text(
                        prompt=prompt,
                        system_instruction=system_instruction,
                        temperature=temperature,
                        max_output_tokens=max_output_tokens,
                        fallback_reason=reason,
                    ))
                    if ol is not None
                    else None
                ),
                route_to_ollama=route_to_ollama,
                fallback_reason=fallback_reason,
            )
        from app.providers.usage_logger import auto_persist_adapter_usage

        await auto_persist_adapter_usage(
            model_name=result.model,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            total_tokens=result.total_tokens,
            latency_ms=int((time.monotonic() - t0) * 1000),
            provider_used=result.provider_used,
            fallback_reason=result.fallback_reason,
        )
        return result

    def generate_structured(
        self,
        prompt: str,
        response_schema: type[ModelT],
        system_instruction: str | None = None,
        temperature: float = 0.2,
        *,
        route_to_ollama: bool = False,
        fallback_reason: str = "none",
    ) -> ModelT:
        """Synchronously generate structured output across 3-tier failover."""
        if not prompt or not prompt.strip():
            raise GeminiAdapterError("Prompt cannot be empty.")
        if not (isinstance(response_schema, type) and issubclass(response_schema, BaseModel)):
            raise GeminiConfigurationError("response_schema must be a Pydantic BaseModel subclass.")
        if temperature < 0.0 or temperature > 2.0:
            raise GeminiConfigurationError("Temperature must be between 0.0 and 2.0.")

        if self.test_mode and self._client is None and self._key_pool is None and not self._injected_failover_adapters:
            return self._mock_structured_response(response_schema, prompt, system_instruction)

        config = types.GenerateContentConfig(
            temperature=temperature,
            system_instruction=system_instruction,
            response_mime_type="application/json",
            response_schema=response_schema,
        )

        def _gemini_op() -> ModelT:
            def _call(client: Any, active_model: str) -> ModelT:
                res = client.models.generate_content(
                    model=active_model,
                    contents=prompt,
                    config=config,
                )
                return self._parse_structured_response(res, response_schema, model_name=active_model)

            return self._execute_with_retry_sync(_call)

        if self._use_direct_gemini_only(route_to_ollama):
            return _gemini_op()

        ds = self._get_or_init_deepseek()
        ol = self._get_ollama_adapter()
        return self._failover.execute_sync(
            primary_provider=self._primary_provider_name(),
            deepseek_call=(
                (lambda: ds.generate_structured(
                    prompt=prompt,
                    response_schema=response_schema,
                    system_instruction=system_instruction,
                    temperature=temperature,
                ))
                if ds is not None
                else None
            ),
            gemini_call=_gemini_op if self._has_gemini_configured() else None,
            ollama_call=(
                (lambda reason: ol.generate_structured(
                    prompt=prompt,
                    response_schema=response_schema,
                    system_instruction=system_instruction,
                    temperature=temperature,
                    fallback_reason=reason,
                ))
                if ol is not None
                else None
            ),
            route_to_ollama=route_to_ollama,
            fallback_reason=fallback_reason,
        )

    async def agenerate_structured(
        self,
        prompt: str,
        response_schema: type[ModelT],
        system_instruction: str | None = None,
        temperature: float = 0.2,
        *,
        route_to_ollama: bool = False,
        fallback_reason: str = "none",
    ) -> ModelT:
        """Asynchronously generate structured output across 3-tier failover."""
        if not prompt or not prompt.strip():
            raise GeminiAdapterError("Prompt cannot be empty.")
        if not (isinstance(response_schema, type) and issubclass(response_schema, BaseModel)):
            raise GeminiConfigurationError("response_schema must be a Pydantic BaseModel subclass.")
        if temperature < 0.0 or temperature > 2.0:
            raise GeminiConfigurationError("Temperature must be between 0.0 and 2.0.")

        if self.test_mode and self._client is None and self._key_pool is None and not self._injected_failover_adapters:
            return self._mock_structured_response(response_schema, prompt, system_instruction)

        config = types.GenerateContentConfig(
            temperature=temperature,
            system_instruction=system_instruction,
            response_mime_type="application/json",
            response_schema=response_schema,
        )

        async def _gemini_op() -> ModelT:
            async def _call(client: Any, active_model: str) -> ModelT:
                response = await self._acall_generate_content(client, active_model, prompt, config)
                return self._parse_structured_response(response, response_schema, model_name=active_model)

            return await self._execute_with_retry_async(_call)

        if self._use_direct_gemini_only(route_to_ollama):
            return await _gemini_op()

        ds = self._get_or_init_deepseek()
        ol = self._get_ollama_adapter()
        return await self._failover.aexecute(
            primary_provider=self._primary_provider_name(),
            deepseek_call=(
                (lambda: ds.agenerate_structured(
                    prompt=prompt,
                    response_schema=response_schema,
                    system_instruction=system_instruction,
                    temperature=temperature,
                ))
                if ds is not None
                else None
            ),
            gemini_call=_gemini_op if self._has_gemini_configured() else None,
            ollama_call=(
                (lambda reason: ol.agenerate_structured(
                    prompt=prompt,
                    response_schema=response_schema,
                    system_instruction=system_instruction,
                    temperature=temperature,
                    fallback_reason=reason,
                ))
                if ol is not None
                else None
            ),
            route_to_ollama=route_to_ollama,
            fallback_reason=fallback_reason,
        )

    def generate_chat(
        self,
        messages: list[ChatMessage],
        system_instruction: str | None = None,
        temperature: float = 0.7,
        *,
        route_to_ollama: bool = False,
        fallback_reason: str = "none",
    ) -> GeminiResponse:
        """Synchronously generate multi-turn chat across 3-tier failover."""
        if not messages:
            raise GeminiAdapterError("Chat messages list cannot be empty.")
        if temperature < 0.0 or temperature > 2.0:
            raise GeminiConfigurationError("Temperature must be between 0.0 and 2.0.")

        if self.test_mode and self._client is None and self._key_pool is None and not self._injected_failover_adapters:
            return self._mock_chat_response(messages)

        contents, combined_sys = self._format_chat_contents(messages, system_instruction)
        config = types.GenerateContentConfig(
            temperature=temperature,
            system_instruction=combined_sys,
        )

        def _gemini_op() -> GeminiResponse:
            def _call(client: Any, active_model: str) -> GeminiResponse:
                res = client.models.generate_content(
                    model=active_model,
                    contents=contents,
                    config=config,
                )
                return self._extract_response(res, model_name=active_model)

            return self._execute_with_retry_sync(_call)

        if self._use_direct_gemini_only(route_to_ollama):
            return _gemini_op()

        ds = self._get_or_init_deepseek()
        ol = self._get_ollama_adapter()
        return self._failover.execute_sync(
            primary_provider=self._primary_provider_name(),
            deepseek_call=(
                (lambda: ds.generate_chat(
                    messages=messages,
                    system_instruction=system_instruction,
                    temperature=temperature,
                ))
                if ds is not None
                else None
            ),
            gemini_call=_gemini_op if self._has_gemini_configured() else None,
            ollama_call=(
                (lambda reason: ol.generate_chat(
                    messages=messages,
                    system_instruction=system_instruction,
                    temperature=temperature,
                    fallback_reason=reason,
                ))
                if ol is not None
                else None
            ),
            route_to_ollama=route_to_ollama,
            fallback_reason=fallback_reason,
        )

    async def agenerate_chat(
        self,
        messages: list[ChatMessage],
        system_instruction: str | None = None,
        temperature: float = 0.7,
        *,
        route_to_ollama: bool = False,
        fallback_reason: str = "none",
    ) -> GeminiResponse:
        """Asynchronously generate multi-turn chat across 3-tier failover."""
        if not messages:
            raise GeminiAdapterError("Chat messages list cannot be empty.")
        if temperature < 0.0 or temperature > 2.0:
            raise GeminiConfigurationError("Temperature must be between 0.0 and 2.0.")

        if self.test_mode and self._client is None and self._key_pool is None and not self._injected_failover_adapters:
            return self._mock_chat_response(messages)

        contents, combined_sys = self._format_chat_contents(messages, system_instruction)
        config = types.GenerateContentConfig(
            temperature=temperature,
            system_instruction=combined_sys,
        )

        async def _gemini_op() -> GeminiResponse:
            async def _call(client: Any, active_model: str) -> GeminiResponse:
                response = await self._acall_generate_content(client, active_model, contents, config)
                return self._extract_response(response, model_name=active_model)

            return await self._execute_with_retry_async(_call)

        if self._use_direct_gemini_only(route_to_ollama):
            return await _gemini_op()

        ds = self._get_or_init_deepseek()
        ol = self._get_ollama_adapter()
        return await self._failover.aexecute(
            primary_provider=self._primary_provider_name(),
            deepseek_call=(
                (lambda: ds.agenerate_chat(
                    messages=messages,
                    system_instruction=system_instruction,
                    temperature=temperature,
                ))
                if ds is not None
                else None
            ),
            gemini_call=_gemini_op if self._has_gemini_configured() else None,
            ollama_call=(
                (lambda reason: ol.agenerate_chat(
                    messages=messages,
                    system_instruction=system_instruction,
                    temperature=temperature,
                    fallback_reason=reason,
                ))
                if ol is not None
                else None
            ),
            route_to_ollama=route_to_ollama,
            fallback_reason=fallback_reason,
        )

    def extract_text_from_image(
        self,
        image_bytes: bytes,
        mime_type: str = "image/png",
        prompt: str | None = None,
    ) -> str:
        """Extract text from image bytes using Gemini Multimodal vision capabilities.

        Guarded by settings.enable_gemini_ocr: if False, raises GeminiConfigurationError.
        """
        if not getattr(settings, "enable_gemini_ocr", False):
            raise GeminiConfigurationError(
                "Gemini OCR is disabled by configuration (ENABLE_GEMINI_OCR=False)."
            )

        if not image_bytes:
            return ""

        if self.test_mode and self._client is None and self._key_pool is None:
            return "Extracted text via Gemini OCR mock"

        default_prompt = (
            "Extract all text, formulas, diagrams, and written content from this image accurately. "
            "Return only the extracted text without introductory commentary."
        )
        content_prompt = prompt or default_prompt

        def _call_gemini(client: Any, active_model: str) -> str:
            response = client.models.generate_content(
                model=active_model,
                contents=[
                    types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                    content_prompt,
                ],
            )
            return (response.text or "").strip()

        return self._execute_with_retry_sync(_call_gemini)

    async def aextract_text_from_image(
        self,
        image_bytes: bytes,
        mime_type: str = "image/png",
        prompt: str | None = None,
    ) -> str:
        """Asynchronously extract text from image bytes using Gemini Multimodal vision capabilities."""
        return await asyncio.to_thread(
            self.extract_text_from_image,
            image_bytes=image_bytes,
            mime_type=mime_type,
            prompt=prompt,
        )


# ---------------------------------------------------------------------------
# Dependency Injection Provider
# ---------------------------------------------------------------------------


@lru_cache
def get_gemini_adapter() -> GeminiAdapter:
    """FastAPI and dependency injection provider returning cached GeminiAdapter singleton."""
    has_configured_keys = bool(
        getattr(settings, "gemini_api_keys", None)
        or settings.gemini_api_key
        or (
            getattr(settings, "deepseek_enabled", True)
            and getattr(settings, "deepseek_api_key", None)
        )
        or getattr(settings, "ollama_enabled", False)
    )
    return GeminiAdapter(
        test_mode=settings.app_env in ("test", "development") and not has_configured_keys,
        max_retries=1 if settings.app_env == "development" else 3,
        initial_retry_delay=0.1 if settings.app_env == "development" else 0.5,
    )

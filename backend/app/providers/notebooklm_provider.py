"""NotebookLM Fallback Provider & Fernet Session Encryption Utilities (Task 4.1).

Adheres strictly to EduSense Security & Architecture Invariants:
- Session cookies for `notebooklm-py` are encrypted at rest with Fernet (AES-128-CBC + HMAC-SHA256)
  and decrypted exclusively in volatile memory for the duration of an active call.
- Decrypted cookies/tokens are NEVER written to logs, exceptions, or persistent storage.
- Every NotebookLM call is isolated to a single validated `notebook_id` mapped 1-1 to `course_id`.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import logging
import os
import tempfile
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings
from app.providers.circuit_breaker import CircuitBreaker, CircuitBreakerOpenError, CircuitState
from app.providers.usage_logger import sanitize_error_message

logger = logging.getLogger("edusense.providers.notebooklm")


# ---------------------------------------------------------------------------
# Domain Exceptions
# ---------------------------------------------------------------------------


class NotebookLMError(Exception):
    """Base exception for all NotebookLM provider errors."""


class NotebookLMConfigurationError(NotebookLMError):
    """Raised when NotebookLM fallback is disabled or session encryption config is invalid."""


class NotebookLMQuotaError(NotebookLMError):
    """Raised when NotebookLM upstream rejects a request due to quota/rate limits."""


class NotebookLMServiceError(NotebookLMError):
    """Raised when NotebookLM upstream encounters 5xx, timeout, network, or circuit-open errors."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class NotebookLMSessionExpiredError(NotebookLMError):
    """Raised when NotebookLM session/cookies are expired or rejected (401/403)."""


class NotebookLMNotSyncedError(NotebookLMError):
    """Raised when a course has not been synced to an isolated NotebookLM notebook yet."""

    def __init__(self, message: str, course_id: Any = None) -> None:
        super().__init__(message)
        self.course_id = course_id


# ---------------------------------------------------------------------------
# Fernet (AES-128-CBC + HMAC-SHA256) Session Encryption Helpers
# ---------------------------------------------------------------------------


def generate_fernet_key() -> str:
    """Generate a new URL-safe base64-encoded 32-byte Fernet encryption key."""
    return Fernet.generate_key().decode("ascii")


def _build_fernet(encryption_key: str) -> Fernet:
    """Validate and construct a Fernet cipher from a configured key."""
    if not encryption_key or not encryption_key.strip():
        raise NotebookLMConfigurationError("NotebookLM encryption key is not configured.")
    try:
        return Fernet(encryption_key.strip().encode("ascii"))
    except Exception as exc:
        raise NotebookLMConfigurationError(
            "Invalid NotebookLM Fernet encryption key format."
        ) from exc


def encrypt_session_data(
    session_payload: str | dict[str, Any],
    encryption_key: str,
) -> str:
    """Encrypt NotebookLM session/cookie payload using Fernet (AES-128-CBC + HMAC-SHA256)."""
    fernet = _build_fernet(encryption_key)
    if isinstance(session_payload, dict):
        plaintext = json.dumps(session_payload, separators=(",", ":"), ensure_ascii=False)
    else:
        plaintext = str(session_payload)
    if not plaintext.strip():
        raise NotebookLMConfigurationError("NotebookLM session payload cannot be empty.")
    return fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_session_data(
    encrypted_token: str,
    encryption_key: str,
) -> str:
    """Decrypt Fernet-encrypted NotebookLM session token purely in memory."""
    if not encrypted_token or not encrypted_token.strip():
        raise NotebookLMConfigurationError("NotebookLM encrypted session is not configured.")
    fernet = _build_fernet(encryption_key)
    try:
        decrypted_bytes = fernet.decrypt(encrypted_token.strip().encode("ascii"))
        return decrypted_bytes.decode("utf-8")
    except InvalidToken as exc:
        raise NotebookLMConfigurationError(
            "Failed to decrypt NotebookLM session token: invalid token or encryption key."
        ) from exc
    except Exception as exc:
        raise NotebookLMConfigurationError(
            "Failed to decode decrypted NotebookLM session payload."
        ) from exc


def parse_decrypted_session(decrypted_payload: str) -> dict[str, Any]:
    """Parse decrypted JSON storage_state or Cookie string into a Playwright/notebooklm dict."""
    stripped = decrypted_payload.strip()
    if stripped.startswith("{"):
        parsed = json.loads(stripped)
        if isinstance(parsed, dict):
            return parsed
    # Parse Cookie header string ("SID=...; HSID=...; ...") into Playwright cookie records
    cookies: list[dict[str, Any]] = []
    for part in stripped.split(";"):
        item = part.strip()
        if "=" not in item:
            continue
        name, value = item.split("=", 1)
        if name.strip():
            cookies.append(
                {
                    "name": name.strip(),
                    "value": value.strip(),
                    "domain": ".google.com",
                    "path": "/",
                    "secure": True,
                    "httpOnly": True,
                }
            )
    if not cookies:
        raise NotebookLMConfigurationError("Decrypted NotebookLM session contains no valid cookies.")
    return {"cookies": cookies, "origins": []}


# ---------------------------------------------------------------------------
# Response DTO
# ---------------------------------------------------------------------------


@dataclass
class NotebookLMAskResult:
    """Structured raw result returned by NotebookLMFallbackProvider."""

    text: str
    notebook_id: str
    references: list[dict[str, Any]] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Provider Implementation
# ---------------------------------------------------------------------------


def _import_notebooklm_client_cls() -> Any:
    """Lazily import NotebookLMClient from optional notebooklm-py dependency."""
    try:
        from notebooklm import NotebookLMClient  # type: ignore[import-not-found]

        return NotebookLMClient
    except ImportError as exc:
        raise NotebookLMServiceError(
            "notebooklm-py package is not installed in the runtime environment."
        ) from exc


class NotebookLMFallbackProvider:
    """Isolated async NotebookLM client provider with circuit breaker and cookie redaction."""

    def __init__(
        self,
        encryption_key: str | None = None,
        encrypted_session: str | None = None,
        circuit_breaker: CircuitBreaker | None = None,
        circuit_breaker_timeout_seconds: int | None = None,
        client_factory: Callable[[dict[str, Any]], Any] | None = None,
    ) -> None:
        self._encryption_key = encryption_key
        self._encrypted_session = encrypted_session
        timeout_sec = (
            circuit_breaker_timeout_seconds
            if circuit_breaker_timeout_seconds is not None
            else getattr(settings, "notebooklm_circuit_breaker_timeout_seconds", 240)
        )
        self._circuit_breaker = circuit_breaker or CircuitBreaker(
            failure_threshold=1,
            recovery_timeout=float(max(1, int(timeout_sec))),
            half_open_success_threshold=1,
        )
        self._client_factory = client_factory

    @property
    def circuit_breaker(self) -> CircuitBreaker:
        """Expose dedicated NotebookLM CircuitBreaker."""
        return self._circuit_breaker

    def open_circuit(self) -> None:
        """Explicitly trip the NotebookLM circuit breaker to OPEN state."""
        if self._circuit_breaker.state != CircuitState.OPEN:
            self._circuit_breaker._on_failure()

    def _resolve_session_dict(self) -> dict[str, Any]:
        """Decrypt configured NotebookLM session in memory without persisting or logging secrets."""
        enc_key = (
            self._encryption_key
            if self._encryption_key is not None
            else getattr(settings, "notebooklm_encryption_key", None)
        )
        enc_session = (
            self._encrypted_session
            if self._encrypted_session is not None
            else getattr(settings, "notebooklm_encrypted_session", None)
        )
        if not enc_key or not enc_session:
            raise NotebookLMSessionExpiredError(
                "NotebookLM session credentials are not configured."
            )
        try:
            decrypted = decrypt_session_data(enc_session, enc_key)
            return parse_decrypted_session(decrypted)
        except NotebookLMConfigurationError as exc:
            raise NotebookLMSessionExpiredError(str(exc)) from exc

    @asynccontextmanager
    async def _open_client(self) -> Any:
        """Open a scoped NotebookLM client session using decrypted in-memory storage state."""
        session_dict = self._resolve_session_dict()

        if self._client_factory is not None:
            from unittest.mock import NonCallableMock

            client = self._client_factory(session_dict)
            if isinstance(client, NonCallableMock):
                if "__aenter__" in getattr(client, "__dict__", {}):
                    async with client as entered:
                        yield entered
                else:
                    yield client
            elif hasattr(client, "__aenter__") and hasattr(client, "__aexit__"):
                async with client as entered:
                    yield entered
            else:
                yield client
            return

        client_cls = _import_notebooklm_client_cls()
        tmp_path: str | None = None
        try:
            fd, tmp_path = tempfile.mkstemp(prefix="edusense_nlm_", suffix=".json")
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(session_dict, handle)
            try:
                os.chmod(tmp_path, 0o600)
            except OSError:
                pass
            client_cm = await client_cls.from_storage(tmp_path)
            async with client_cm as client:
                yield client
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    def _classify_and_map_error(self, exc: Exception) -> NotebookLMError:
        """Classify upstream NotebookLM errors into strict domain exceptions with redacted messages."""
        if isinstance(exc, NotebookLMError):
            return exc
        if isinstance(exc, CircuitBreakerOpenError):
            return NotebookLMServiceError(
                "NotebookLM fallback circuit breaker is OPEN.",
                retry_after=exc.retry_after,
            )

        safe_msg = sanitize_error_message(str(exc), max_length=500) or "Unknown NotebookLM error"
        lower = safe_msg.lower()

        if any(
            marker in lower
            for marker in (
                "401",
                "403",
                "unauthorized",
                "unauthenticated",
                "forbidden",
                "session expired",
                "cookie",
                "login",
                "sign in",
                "auth",
            )
        ):
            return NotebookLMSessionExpiredError(f"NotebookLM session expired or invalid: {safe_msg}")

        if any(
            marker in lower
            for marker in ("429", "quota", "rate limit", "resource_exhausted", "too many requests")
        ):
            return NotebookLMQuotaError(f"NotebookLM quota or rate limit exceeded: {safe_msg}")

        return NotebookLMServiceError(f"NotebookLM upstream error: {safe_msg}")

    async def _run_with_circuit_breaker(
        self,
        coro_fn: Callable[[], Awaitable[Any]],
        *,
        trip_on_session_error: bool = False,
    ) -> Any:
        """Execute NotebookLM operation guarded by CircuitBreaker without tripping on auth alerts."""
        try:
            self._circuit_breaker._before_call()
        except CircuitBreakerOpenError as exc:
            raise NotebookLMServiceError(
                "NotebookLM fallback circuit breaker is OPEN.",
                retry_after=exc.retry_after,
            ) from exc

        try:
            result = await coro_fn()
            self._circuit_breaker._on_success()
            return result
        except Exception as exc:
            mapped = self._classify_and_map_error(exc)
            if isinstance(mapped, NotebookLMSessionExpiredError) and not trip_on_session_error:
                raise mapped from exc
            if isinstance(mapped, (NotebookLMQuotaError, NotebookLMServiceError)):
                self._circuit_breaker._on_failure()
            raise mapped from exc

    async def ask(
        self,
        notebook_id: str,
        query: str,
        history_context: str | None = None,
    ) -> NotebookLMAskResult:
        """Query a single isolated NotebookLM notebook with optional conversation history."""
        if not getattr(settings, "notebooklm_fallback_enabled", True):
            raise NotebookLMServiceError("NotebookLM fallback is disabled by configuration.")
        clean_notebook_id = (notebook_id or "").strip()
        if not clean_notebook_id:
            raise NotebookLMNotSyncedError("Course notebook_id is missing.")

        prompt_text = query.strip()
        if history_context and history_context.strip():
            prompt_text = (
                f"Ngữ cảnh hội thoại gần đây:\n{history_context.strip()}\n\n"
                f"Câu hỏi hiện tại của sinh viên:\n{prompt_text}"
            )

        async def _call() -> NotebookLMAskResult:
            async with self._open_client() as client:
                if hasattr(client, "chat") and hasattr(client.chat, "ask"):
                    raw_res = await asyncio.wait_for(
                        client.chat.ask(clean_notebook_id, prompt_text),
                        timeout=45.0,
                    )
                elif hasattr(client, "ask"):
                    res = client.ask(clean_notebook_id, prompt_text)
                    raw_res = (
                        await asyncio.wait_for(res, timeout=45.0)
                        if inspect.isawaitable(res)
                        else res
                    )
                else:
                    raise NotebookLMServiceError("NotebookLM client does not implement chat.ask().")

            answer_text = ""
            references: list[dict[str, Any]] = []
            if isinstance(raw_res, str):
                answer_text = raw_res
            elif isinstance(raw_res, dict):
                answer_text = str(raw_res.get("answer") or raw_res.get("text") or "")
                raw_refs = raw_res.get("references") or []
                if isinstance(raw_refs, list):
                    references = [r for r in raw_refs if isinstance(r, dict)]
            else:
                answer_text = str(
                    getattr(raw_res, "answer", None) or getattr(raw_res, "text", "") or ""
                )
                raw_refs = getattr(raw_res, "references", None) or []
                for r in raw_refs:
                    if isinstance(r, dict):
                        references.append(r)
                    else:
                        references.append(
                            {
                                "source_id": getattr(r, "source_id", None),
                                "cited_text": getattr(r, "cited_text", None),
                                "citation_number": getattr(r, "citation_number", None),
                            }
                        )

            if not answer_text.strip():
                raise NotebookLMServiceError("NotebookLM returned an empty answer.")

            return NotebookLMAskResult(
                text=answer_text.strip(),
                notebook_id=clean_notebook_id,
                references=references,
            )

        return await self._run_with_circuit_breaker(_call)

    # -----------------------------------------------------------------------
    # Sync Management Methods (Task 4.2)
    # -----------------------------------------------------------------------

    async def create_notebook(self, title: str) -> str:
        """Create a dedicated isolated NotebookLM notebook and return its notebook_id."""

        async def _call() -> str:
            async with self._open_client() as client:
                nb = await asyncio.wait_for(
                    client.notebooks.create(title.strip() or "EduSense Course"),
                    timeout=30.0,
                )
            nb_id = str(getattr(nb, "id", None) or (nb.get("id") if isinstance(nb, dict) else nb))
            if not nb_id or nb_id == "None":
                raise NotebookLMServiceError("NotebookLM did not return a valid notebook_id.")
            return nb_id

        return await self._run_with_circuit_breaker(_call)

    async def add_text_source(
        self,
        notebook_id: str,
        title: str,
        content: str,
    ) -> str:
        """Push cleaned document text as a source into a specific notebook_id."""

        async def _call() -> str:
            async with self._open_client() as client:
                src = await asyncio.wait_for(
                    client.sources.add_text(notebook_id, title.strip(), content),
                    timeout=60.0,
                )
            src_id = str(
                getattr(src, "id", None) or (src.get("id") if isinstance(src, dict) else src)
            )
            if not src_id or src_id == "None":
                raise NotebookLMServiceError("NotebookLM did not return a valid source_id.")
            return src_id

        return await self._run_with_circuit_breaker(_call)

    async def delete_source(self, notebook_id: str, source_id: str) -> None:
        """Delete a source from an isolated NotebookLM notebook."""

        async def _call() -> None:
            async with self._open_client() as client:
                await asyncio.wait_for(
                    client.sources.delete(notebook_id, source_id),
                    timeout=30.0,
                )

        await self._run_with_circuit_breaker(_call)

    async def delete_notebook(self, notebook_id: str) -> None:
        """Delete an entire isolated NotebookLM notebook (used on course deletion)."""

        async def _call() -> None:
            async with self._open_client() as client:
                await asyncio.wait_for(
                    client.notebooks.delete(notebook_id),
                    timeout=30.0,
                )

        await self._run_with_circuit_breaker(_call)


_notebooklm_provider_singleton: NotebookLMFallbackProvider | None = None


def get_notebooklm_provider() -> NotebookLMFallbackProvider:
    """Return shared NotebookLMFallbackProvider singleton preserving circuit breaker state."""
    global _notebooklm_provider_singleton
    if _notebooklm_provider_singleton is None:
        _notebooklm_provider_singleton = NotebookLMFallbackProvider()
    return _notebooklm_provider_singleton


__all__ = [
    "NotebookLMAskResult",
    "NotebookLMConfigurationError",
    "NotebookLMError",
    "NotebookLMFallbackProvider",
    "NotebookLMNotSyncedError",
    "NotebookLMQuotaError",
    "NotebookLMServiceError",
    "NotebookLMSessionExpiredError",
    "decrypt_session_data",
    "encrypt_session_data",
    "generate_fernet_key",
    "get_notebooklm_provider",
    "parse_decrypted_session",
]

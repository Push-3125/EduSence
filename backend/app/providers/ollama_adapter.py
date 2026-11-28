"""Local Ollama LLM Adapter for EduSense Tier-3 Failover & Budget Fallback (YC 12 & YC 13).

Implements all YC 13 requirements inside `app/providers/` (Invariant 4: Single AI Gateway):
- Flexible endpoint via `OLLAMA_BASE_URL` (e.g. `http://host.docker.internal:11434` or `http://ollama:11434`)
  and model via `OLLAMA_MODEL` (default `qwen2.5:3b`, easily switched to `qwen2.5:7b`).
- Dedicated local timeout (`OLLAMA_TIMEOUT_SECONDS`, 60–90s default 75s).
- Anti-overload concurrency limiter (`OLLAMA_MAX_CONCURRENCY`, default 2) using per-loop
  `asyncio.Semaphore` (async) and `threading.BoundedSemaphore` (sync) with fast fail on saturation.
- Automatic prompt compaction (`compact_prompt_for_ollama`) reducing context length and verbose
  boilerplate instructions while preserving `<untrusted_student_context>` security fencing.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import threading
import weakref
from typing import TYPE_CHECKING, Any, TypeVar

import httpx
from pydantic import BaseModel

from app.core.config import settings
from app.services.token_budget_service import count_tokens, truncate_text_to_tokens

if TYPE_CHECKING:
    from app.providers.gemini_adapter import ChatMessage, GeminiResponse

ModelT = TypeVar("ModelT", bound=BaseModel)

logger = logging.getLogger("edusense.providers.ollama")


# ---------------------------------------------------------------------------
# Domain Exceptions
# ---------------------------------------------------------------------------


class OllamaAdapterError(Exception):
    """Base exception raised when a Local Ollama call fails."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        is_timeout: bool = False,
        is_overloaded: bool = False,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.is_timeout = is_timeout
        self.is_overloaded = is_overloaded


class OllamaTimeoutError(OllamaAdapterError):
    """Raised when a Local Ollama request exceeds OLLAMA_TIMEOUT_SECONDS."""

    def __init__(self, message: str = "Local Ollama request timed out.") -> None:
        super().__init__(message, is_timeout=True)


class OllamaUnavailableError(OllamaAdapterError):
    """Raised when Local Ollama is stopped, unreachable, or returns HTTP 5xx."""


class OllamaOverloadedError(OllamaAdapterError):
    """Raised when Local Ollama concurrency semaphore is saturated."""

    def __init__(self, message: str = "Local Ollama concurrency limit reached.") -> None:
        super().__init__(message, is_overloaded=True)


# ---------------------------------------------------------------------------
# Automatic Prompt Compaction for Local Ollama (YC 13)
# ---------------------------------------------------------------------------

_UNTRUSTED_BLOCK_RE = re.compile(
    r"(<untrusted_student_context>)(.*?)(</untrusted_student_context>)",
    re.DOTALL | re.IGNORECASE,
)


def _strip_verbose_boilerplate(text: str) -> str:
    """Remove verbose formatting boilerplate while retaining core instructions and security rules."""
    if not text:
        return ""
    cleaned = text
    try:
        from app.core.prompts import (
            AI_JSON_FORMAT_INSTRUCTIONS,
            AI_OUTPUT_FORMAT_INSTRUCTIONS,
            EDUSENSE_AUDIENCE_AND_TONE_INSTRUCTION,
        )

        for boilerplate in (
            AI_OUTPUT_FORMAT_INSTRUCTIONS,
            AI_JSON_FORMAT_INSTRUCTIONS,
            EDUSENSE_AUDIENCE_AND_TONE_INSTRUCTION,
        ):
            if boilerplate and boilerplate in cleaned:
                cleaned = cleaned.replace(boilerplate, "")
    except Exception as exc:
        logger.debug("Boilerplate stripping skipped: %s", exc)

    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def compact_prompt_for_ollama(
    prompt: str,
    system_instruction: str | None = None,
    *,
    max_prompt_tokens: int | None = None,
    max_system_tokens: int | None = None,
) -> tuple[str, str | None]:
    """Automatically shorten prompt & system instruction for fast CPU Local Ollama inference.

    Preserves `<untrusted_student_context>...</untrusted_student_context>` security fencing
    (Invariant 13) and `<user_query>` while trimming excess context and verbose formatting guides.
    """
    prompt_limit = max(
        256,
        int(
            max_prompt_tokens
            if max_prompt_tokens is not None
            else getattr(settings, "ollama_prompt_max_input_tokens", 2000)
        ),
    )
    sys_limit = max(
        128,
        int(
            max_system_tokens
            if max_system_tokens is not None
            else getattr(settings, "ollama_system_max_tokens", 500)
        ),
    )

    compacted_sys: str | None = None
    if system_instruction and system_instruction.strip():
        stripped_sys = _strip_verbose_boilerplate(system_instruction)
        if count_tokens(stripped_sys) > sys_limit:
            stripped_sys = truncate_text_to_tokens(stripped_sys, sys_limit).strip()
        compacted_sys = stripped_sys or None

    cleaned_prompt = _strip_verbose_boilerplate(prompt)
    if count_tokens(cleaned_prompt) <= prompt_limit:
        return cleaned_prompt, compacted_sys

    # Preserve untrusted context fencing & user query by shrinking only the fenced context first
    match = _UNTRUSTED_BLOCK_RE.search(cleaned_prompt)
    if match:
        open_tag, inner_context, close_tag = match.group(1), match.group(2), match.group(3)
        outer_without_inner = (
            cleaned_prompt[: match.start()]
            + open_tag
            + "\n"
            + close_tag
            + cleaned_prompt[match.end() :]
        )
        outer_tokens = count_tokens(outer_without_inner)
        inner_budget = max(200, prompt_limit - outer_tokens - 16)
        trimmed_inner = truncate_text_to_tokens(inner_context.strip(), inner_budget).strip()
        rebuilt = (
            cleaned_prompt[: match.start()]
            + f"{open_tag}\n{trimmed_inner}\n{close_tag}"
            + cleaned_prompt[match.end() :]
        )
        if count_tokens(rebuilt) <= prompt_limit:
            return rebuilt, compacted_sys
        return truncate_text_to_tokens(rebuilt, prompt_limit).strip(), compacted_sys

    return truncate_text_to_tokens(cleaned_prompt, prompt_limit).strip(), compacted_sys


# ---------------------------------------------------------------------------
# Local Ollama Adapter Implementation
# ---------------------------------------------------------------------------


class OllamaAdapter:
    """Async and sync client for Local Ollama `/api/chat` with semaphore concurrency limiting."""

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout_seconds: float | None = None,
        max_concurrency: int | None = None,
        enabled: bool | None = None,
        acquire_timeout_seconds: float | None = None,
    ) -> None:
        self._enabled_override = enabled
        self._base_url = (
            (base_url if base_url is not None else getattr(settings, "ollama_base_url", ""))
            or "http://host.docker.internal:11434"
        ).rstrip("/")
        self._model = (
            (model if model is not None else getattr(settings, "ollama_model", ""))
            or "qwen2.5:3b"
        ).strip()
        resolved_timeout = (
            timeout_seconds
            if timeout_seconds is not None
            else float(getattr(settings, "ollama_timeout_seconds", 75))
        )
        self._timeout = max(5.0, float(resolved_timeout))

        resolved_conc = (
            max_concurrency
            if max_concurrency is not None
            else int(getattr(settings, "ollama_max_concurrency", 2))
        )
        self._max_concurrency = max(1, min(resolved_conc, 8))
        self._acquire_timeout = (
            max(0.05, float(acquire_timeout_seconds))
            if acquire_timeout_seconds is not None
            else min(15.0, max(1.0, self._timeout * 0.25))
        )

        # Thread-safe sync semaphore + per-event-loop async semaphores (safe across pytest loops)
        self._sync_semaphore = threading.BoundedSemaphore(self._max_concurrency)
        self._async_semaphores: weakref.WeakKeyDictionary[
            asyncio.AbstractEventLoop, asyncio.Semaphore
        ] = weakref.WeakKeyDictionary()
        self._sem_lock = threading.Lock()

    @property
    def is_configured(self) -> bool:
        """Return True when Local Ollama is enabled and has a base URL & model."""
        enabled = (
            self._enabled_override
            if self._enabled_override is not None
            else bool(getattr(settings, "ollama_enabled", False))
        )
        return bool(enabled and self._base_url and self._model)

    @property
    def model(self) -> str:
        """Return configured Ollama model name (e.g. qwen2.5:3b)."""
        return self._model

    @property
    def base_url(self) -> str:
        """Return configured Ollama base URL."""
        return self._base_url

    @property
    def max_concurrency(self) -> int:
        """Return configured max concurrent requests allowed to Local Ollama."""
        return self._max_concurrency

    @property
    def timeout_seconds(self) -> float:
        """Return configured HTTP timeout for Local Ollama calls."""
        return self._timeout

    def _get_async_semaphore(self) -> asyncio.Semaphore:
        loop = asyncio.get_running_loop()
        with self._sem_lock:
            sem = self._async_semaphores.get(loop)
            if sem is None:
                sem = asyncio.Semaphore(self._max_concurrency)
                self._async_semaphores[loop] = sem
            return sem

    def _build_messages(
        self,
        user_content: str | None = None,
        messages: list[ChatMessage] | None = None,
        system_instruction: str | None = None,
    ) -> list[dict[str, str]]:
        out: list[dict[str, str]] = []
        if system_instruction and system_instruction.strip():
            out.append({"role": "system", "content": system_instruction.strip()})
        if messages:
            # Keep only the most recent 6 turns and compact per-message length for fast local CPU
            recent = messages[-6:]
            for msg in recent:
                role = "assistant" if msg.role == "model" else msg.role
                if role not in {"system", "user", "assistant"}:
                    role = "user"
                trimmed = truncate_text_to_tokens(msg.content.strip(), 500)
                if trimmed:
                    out.append({"role": role, "content": trimmed})
        elif user_content is not None:
            out.append({"role": "user", "content": user_content})
        return out

    def _parse_response(
        self,
        data: dict[str, Any],
        *,
        fallback_reason: str = "cloud_outage",
    ) -> GeminiResponse:
        from app.providers.gemini_adapter import GeminiResponse

        message = data.get("message") or {}
        text = str(message.get("content") or data.get("response") or "")
        prompt_tokens = max(0, int(data.get("prompt_eval_count") or 0))
        completion_tokens = max(0, int(data.get("eval_count") or 0))
        total_tokens = prompt_tokens + completion_tokens
        done_reason = data.get("done_reason") or ("stop" if data.get("done") else None)
        resolved_model = str(data.get("model") or self._model)
        return GeminiResponse(
            text=text,
            model=resolved_model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            finish_reason=str(done_reason) if done_reason is not None else None,
            provider_used="ollama",
            fallback_reason=fallback_reason,
        )

    @staticmethod
    def _extract_json_payload(raw_text: str) -> str:
        """Strip code fences or surrounding prose to isolate a valid JSON object/array."""
        cleaned = (raw_text or "").strip()
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            cleaned = "\n".join(lines).strip()
        if not cleaned.startswith(("{", "[")):
            obj_start = cleaned.find("{")
            obj_end = cleaned.rfind("}")
            if obj_start != -1 and obj_end > obj_start:
                cleaned = cleaned[obj_start : obj_end + 1]
        return cleaned

    @classmethod
    def _validate_structured_output(
        cls, raw_text: str, response_schema: type[ModelT]
    ) -> ModelT:
        clean_text = cls._extract_json_payload(raw_text)
        try:
            return response_schema.model_validate_json(clean_text)
        except Exception:
            from app.core.prompts import sanitize_json_latex_escapes

            fixed_text = sanitize_json_latex_escapes(clean_text)
            return response_schema.model_validate_json(fixed_text)

    @staticmethod
    def _build_structured_system_prompt(
        response_schema: type[ModelT],
        system_instruction: str | None,
    ) -> str:
        schema_json = json.dumps(response_schema.model_json_schema(), ensure_ascii=False)
        schema_guide = (
            "Return ONLY a valid JSON object conforming strictly to this JSON Schema "
            "(no markdown fences, no extra prose):\n"
            f"{schema_json}"
        )
        if system_instruction and system_instruction.strip():
            return f"{system_instruction.strip()}\n\n{schema_guide}"
        return schema_guide

    async def _apost(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.is_configured:
            raise OllamaUnavailableError("Local Ollama is disabled or not configured.")

        sem = self._get_async_semaphore()
        try:
            await asyncio.wait_for(sem.acquire(), timeout=self._acquire_timeout)
        except TimeoutError as exc:
            raise OllamaOverloadedError(
                f"Local Ollama busy (max_concurrency={self._max_concurrency} saturated)."
            ) from exc

        url = f"{self._base_url}/api/chat"
        try:
            try:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    resp = await client.post(url, json=payload)
            except httpx.TimeoutException as exc:
                raise OllamaTimeoutError(
                    f"Local Ollama timed out after {self._timeout:.0f}s: {type(exc).__name__}"
                ) from exc
            except httpx.HTTPError as exc:
                raise OllamaUnavailableError(
                    f"Local Ollama connection failed: {type(exc).__name__}"
                ) from exc

            if resp.status_code >= 500:
                raise OllamaUnavailableError(
                    f"Local Ollama server error (HTTP {resp.status_code}).",
                    status_code=resp.status_code,
                )
            if resp.status_code >= 400:
                raise OllamaAdapterError(
                    f"Local Ollama API error (HTTP {resp.status_code}).",
                    status_code=resp.status_code,
                )
            try:
                data = resp.json()
            except ValueError as exc:
                raise OllamaAdapterError("Local Ollama returned invalid JSON.") from exc
            if not isinstance(data, dict):
                raise OllamaAdapterError("Local Ollama returned unexpected payload type.")
            return data
        finally:
            sem.release()

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.is_configured:
            raise OllamaUnavailableError("Local Ollama is disabled or not configured.")

        acquired = self._sync_semaphore.acquire(timeout=self._acquire_timeout)
        if not acquired:
            raise OllamaOverloadedError(
                f"Local Ollama busy (max_concurrency={self._max_concurrency} saturated)."
            )

        url = f"{self._base_url}/api/chat"
        try:
            try:
                with httpx.Client(timeout=self._timeout) as client:
                    resp = client.post(url, json=payload)
            except httpx.TimeoutException as exc:
                raise OllamaTimeoutError(
                    f"Local Ollama timed out after {self._timeout:.0f}s: {type(exc).__name__}"
                ) from exc
            except httpx.HTTPError as exc:
                raise OllamaUnavailableError(
                    f"Local Ollama connection failed: {type(exc).__name__}"
                ) from exc

            if resp.status_code >= 500:
                raise OllamaUnavailableError(
                    f"Local Ollama server error (HTTP {resp.status_code}).",
                    status_code=resp.status_code,
                )
            if resp.status_code >= 400:
                raise OllamaAdapterError(
                    f"Local Ollama API error (HTTP {resp.status_code}).",
                    status_code=resp.status_code,
                )
            try:
                data = resp.json()
            except ValueError as exc:
                raise OllamaAdapterError("Local Ollama returned invalid JSON.") from exc
            if not isinstance(data, dict):
                raise OllamaAdapterError("Local Ollama returned unexpected payload type.")
            return data
        finally:
            self._sync_semaphore.release()

    async def ahealth_check(self, timeout_seconds: float = 3.0) -> bool:
        """Check whether the configured Local Ollama server is reachable."""
        if not self.is_configured:
            return False
        try:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                resp = await client.get(f"{self._base_url}/api/tags")
                return resp.status_code == 200
        except Exception:
            return False

    async def agenerate_text(
        self,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 0.7,
        max_output_tokens: int | None = None,
        *,
        fallback_reason: str = "cloud_outage",
    ) -> GeminiResponse:
        """Asynchronously generate text via Local Ollama with automatic prompt compaction."""
        compact_prompt, compact_sys = compact_prompt_for_ollama(prompt, system_instruction)
        options: dict[str, Any] = {"temperature": temperature}
        if max_output_tokens is not None:
            options["num_predict"] = max_output_tokens
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": self._build_messages(
                user_content=compact_prompt,
                system_instruction=compact_sys,
            ),
            "stream": False,
            "options": options,
        }
        data = await self._apost(payload)
        parsed = self._parse_response(data, fallback_reason=fallback_reason)
        from app.providers.usage_logger import record_last_llm_usage

        record_last_llm_usage(
            prompt_tokens=parsed.prompt_tokens,
            completion_tokens=parsed.completion_tokens,
            total_tokens=parsed.total_tokens,
            model_name=parsed.model,
            provider_used="ollama",
            fallback_reason=fallback_reason,
        )
        return parsed

    def generate_text(
        self,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 0.7,
        max_output_tokens: int | None = None,
        *,
        fallback_reason: str = "cloud_outage",
    ) -> GeminiResponse:
        """Synchronously generate text via Local Ollama with automatic prompt compaction."""
        compact_prompt, compact_sys = compact_prompt_for_ollama(prompt, system_instruction)
        options: dict[str, Any] = {"temperature": temperature}
        if max_output_tokens is not None:
            options["num_predict"] = max_output_tokens
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": self._build_messages(
                user_content=compact_prompt,
                system_instruction=compact_sys,
            ),
            "stream": False,
            "options": options,
        }
        data = self._post(payload)
        parsed = self._parse_response(data, fallback_reason=fallback_reason)
        from app.providers.usage_logger import record_last_llm_usage

        record_last_llm_usage(
            prompt_tokens=parsed.prompt_tokens,
            completion_tokens=parsed.completion_tokens,
            total_tokens=parsed.total_tokens,
            model_name=parsed.model,
            provider_used="ollama",
            fallback_reason=fallback_reason,
        )
        return parsed

    async def agenerate_chat(
        self,
        messages: list[ChatMessage],
        system_instruction: str | None = None,
        temperature: float = 0.7,
        *,
        fallback_reason: str = "cloud_outage",
    ) -> GeminiResponse:
        """Asynchronously generate multi-turn chat reply via Local Ollama."""
        _, compact_sys = compact_prompt_for_ollama("", system_instruction)
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": self._build_messages(
                messages=messages,
                system_instruction=compact_sys,
            ),
            "stream": False,
            "options": {"temperature": temperature},
        }
        data = await self._apost(payload)
        parsed = self._parse_response(data, fallback_reason=fallback_reason)
        from app.providers.usage_logger import record_last_llm_usage

        record_last_llm_usage(
            prompt_tokens=parsed.prompt_tokens,
            completion_tokens=parsed.completion_tokens,
            total_tokens=parsed.total_tokens,
            model_name=parsed.model,
            provider_used="ollama",
            fallback_reason=fallback_reason,
        )
        return parsed

    def generate_chat(
        self,
        messages: list[ChatMessage],
        system_instruction: str | None = None,
        temperature: float = 0.7,
        *,
        fallback_reason: str = "cloud_outage",
    ) -> GeminiResponse:
        """Synchronously generate multi-turn chat reply via Local Ollama."""
        _, compact_sys = compact_prompt_for_ollama("", system_instruction)
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": self._build_messages(
                messages=messages,
                system_instruction=compact_sys,
            ),
            "stream": False,
            "options": {"temperature": temperature},
        }
        data = self._post(payload)
        parsed = self._parse_response(data, fallback_reason=fallback_reason)
        from app.providers.usage_logger import record_last_llm_usage

        record_last_llm_usage(
            prompt_tokens=parsed.prompt_tokens,
            completion_tokens=parsed.completion_tokens,
            total_tokens=parsed.total_tokens,
            model_name=parsed.model,
            provider_used="ollama",
            fallback_reason=fallback_reason,
        )
        return parsed

    async def agenerate_structured(
        self,
        prompt: str,
        response_schema: type[ModelT],
        system_instruction: str | None = None,
        temperature: float = 0.2,
        *,
        fallback_reason: str = "cloud_outage",
    ) -> ModelT:
        """Asynchronously generate structured JSON validated against response_schema via Ollama."""
        compact_prompt, compact_sys = compact_prompt_for_ollama(prompt, system_instruction)
        structured_sys = self._build_structured_system_prompt(response_schema, compact_sys)
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": self._build_messages(
                user_content=compact_prompt,
                system_instruction=structured_sys,
            ),
            "stream": False,
            "format": "json",
            "options": {"temperature": temperature},
        }
        data = await self._apost(payload)
        parsed = self._parse_response(data, fallback_reason=fallback_reason)
        from app.providers.usage_logger import record_last_llm_usage

        record_last_llm_usage(
            prompt_tokens=parsed.prompt_tokens,
            completion_tokens=parsed.completion_tokens,
            total_tokens=parsed.total_tokens,
            model_name=parsed.model,
            provider_used="ollama",
            fallback_reason=fallback_reason,
        )
        return self._validate_structured_output(parsed.text, response_schema)

    def generate_structured(
        self,
        prompt: str,
        response_schema: type[ModelT],
        system_instruction: str | None = None,
        temperature: float = 0.2,
        *,
        fallback_reason: str = "cloud_outage",
    ) -> ModelT:
        """Synchronously generate structured JSON validated against response_schema via Ollama."""
        compact_prompt, compact_sys = compact_prompt_for_ollama(prompt, system_instruction)
        structured_sys = self._build_structured_system_prompt(response_schema, compact_sys)
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": self._build_messages(
                user_content=compact_prompt,
                system_instruction=structured_sys,
            ),
            "stream": False,
            "format": "json",
            "options": {"temperature": temperature},
        }
        data = self._post(payload)
        parsed = self._parse_response(data, fallback_reason=fallback_reason)
        from app.providers.usage_logger import record_last_llm_usage

        record_last_llm_usage(
            prompt_tokens=parsed.prompt_tokens,
            completion_tokens=parsed.completion_tokens,
            total_tokens=parsed.total_tokens,
            model_name=parsed.model,
            provider_used="ollama",
            fallback_reason=fallback_reason,
        )
        return self._validate_structured_output(parsed.text, response_schema)


__all__ = [
    "OllamaAdapter",
    "OllamaAdapterError",
    "OllamaOverloadedError",
    "OllamaTimeoutError",
    "OllamaUnavailableError",
    "compact_prompt_for_ollama",
]

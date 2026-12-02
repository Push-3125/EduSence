"""Local Ollama LLM Adapter for EduSense Tier-3 Failover & Budget Fallback (YC 12 & 13).

Implements:
- Configurable endpoint (`OLLAMA_BASE_URL`) and model (`OLLAMA_MODEL`, default `qwen2.5:3b`).
- Dedicated local timeout (`OLLAMA_TIMEOUT_SECONDS`, default 75s).
- Cluster-wide concurrency limit (`OLLAMA_MAX_CONCURRENCY`, default 2) using atomic Redis Lua
  slot counting + local semaphore fallback (Audit #3).
- Safe prompt compaction (`compact_prompt_for_ollama`) that ALWAYS preserves both
  `</untrusted_student_context>` closing tag and `<user_query>` (Audit #24).
- Records real token counts via `record_last_llm_usage(..., provider_used="ollama")` ($0.00).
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

from app.clients.redis_client import get_redis_client, get_shared_http_client
from app.core.config import settings
from app.services.token_budget_service import count_tokens, truncate_text_to_tokens

if TYPE_CHECKING:
    from app.providers.gemini_adapter import ChatMessage, GeminiResponse

ModelT = TypeVar("ModelT", bound=BaseModel)

logger = logging.getLogger("edusense.providers.ollama")

_OLLAMA_INFLIGHT_KEY = "edusense:ollama:inflight"

_ACQUIRE_SLOT_LUA = """
local key = KEYS[1]
local limit = tonumber(ARGV[1])
local ttl = tonumber(ARGV[2])
local cur = tonumber(redis.call('GET', key) or '0')
if cur >= limit then
    return 0
end
redis.call('INCR', key)
redis.call('EXPIRE', key, ttl)
return 1
"""

_RELEASE_SLOT_LUA = """
local key = KEYS[1]
local cur = tonumber(redis.call('GET', key) or '0')
if cur <= 1 then
    redis.call('DEL', key)
    return 0
end
return redis.call('DECR', key)
"""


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
    """Raised when Local Ollama concurrency limit is saturated."""

    def __init__(self, message: str = "Local Ollama concurrency limit reached.") -> None:
        super().__init__(message, is_overloaded=True)


# ---------------------------------------------------------------------------
# Safe Prompt Compaction for Small Local Models (Audit #24)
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
    except Exception:
        pass
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


def compact_prompt_for_ollama(
    prompt: str,
    system_instruction: str | None = None,
    *,
    max_prompt_tokens: int | None = None,
    max_system_tokens: int | None = None,
) -> tuple[str, str | None]:
    """Shorten prompt & system instruction for CPU Ollama while preserving security tags & user_query."""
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

    compact_sys: str | None = None
    if system_instruction and system_instruction.strip():
        stripped_sys = _strip_verbose_boilerplate(system_instruction)
        compact_sys = (
            truncate_text_to_tokens(stripped_sys, sys_limit)
            if count_tokens(stripped_sys) > sys_limit
            else stripped_sys
        )

    cleaned_prompt = _strip_verbose_boilerplate(prompt or "")
    if not cleaned_prompt or count_tokens(cleaned_prompt) <= prompt_limit:
        return cleaned_prompt, compact_sys

    match = _UNTRUSTED_BLOCK_RE.search(cleaned_prompt)
    if match:
        prefix = cleaned_prompt[: match.start()]
        open_tag, inner_body, close_tag = match.group(1), match.group(2), match.group(3)
        suffix = cleaned_prompt[match.end() :]
        # Audit #24: ALWAYS preserve prefix + closing tag + suffix (which holds <user_query>)
        frame_tokens = count_tokens(prefix) + count_tokens(open_tag) + count_tokens(close_tag) + count_tokens(suffix)
        remaining_for_inner = max(64, prompt_limit - frame_tokens)
        trimmed_inner = truncate_text_to_tokens(inner_body.strip(), remaining_for_inner)
        compacted = f"{prefix}{open_tag}\n{trimmed_inner}\n{close_tag}{suffix}"
        return compacted, compact_sys

    # No untrusted block: keep tail if <user_query> exists, else clean token truncation
    uq_idx = cleaned_prompt.lower().find("<user_query>")
    if uq_idx > 0:
        head = cleaned_prompt[:uq_idx]
        tail = cleaned_prompt[uq_idx:]
        tail_tokens = count_tokens(tail)
        head_budget = max(64, prompt_limit - tail_tokens)
        return f"{truncate_text_to_tokens(head, head_budget)}\n{tail}", compact_sys

    return truncate_text_to_tokens(cleaned_prompt, prompt_limit), compact_sys


# ---------------------------------------------------------------------------
# Ollama Adapter Implementation
# ---------------------------------------------------------------------------


class OllamaAdapter:
    """Async & sync client for Local Ollama `/api/chat` with cluster concurrency protection."""

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout_seconds: float | None = None,
        max_concurrency: int | None = None,
        use_redis_semaphore: bool = True,
    ) -> None:
        self._base_url = (
            (base_url if base_url is not None else settings.ollama_base_url)
            or "http://host.docker.internal:11434"
        ).rstrip("/")
        self._model = (model if model is not None else settings.ollama_model) or "qwen2.5:3b"
        self._timeout = float(
            timeout_seconds if timeout_seconds is not None else settings.ollama_timeout_seconds
        )
        self._max_concurrency = max(
            1,
            int(
                max_concurrency
                if max_concurrency is not None
                else settings.ollama_max_concurrency
            ),
        )
        self._use_redis_semaphore = use_redis_semaphore
        self._sync_sem = threading.BoundedSemaphore(self._max_concurrency)
        self._async_sems: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = (
            weakref.WeakKeyDictionary()
        )

    @property
    def is_configured(self) -> bool:
        return bool(getattr(settings, "ollama_enabled", False) and self._base_url and self._model)

    @property
    def model(self) -> str:
        return self._model

    def _get_async_semaphore(self) -> asyncio.Semaphore:
        loop = asyncio.get_running_loop()
        sem = self._async_sems.get(loop)
        if sem is None:
            sem = asyncio.Semaphore(self._max_concurrency)
            self._async_sems[loop] = sem
        return sem

    async def _acquire_cluster_slot(self) -> bool:
        """Acquire a cluster-wide Redis concurrency slot if Redis is reachable (Audit #3)."""
        if not self._use_redis_semaphore:
            return False
        try:
            redis: Any = get_redis_client()
            ttl = max(30, int(self._timeout) + 15)
            acquired = await redis.eval(
                _ACQUIRE_SLOT_LUA,
                1,
                _OLLAMA_INFLIGHT_KEY,
                str(self._max_concurrency),
                str(ttl),
            )
            if int(acquired) == 0:
                raise OllamaOverloadedError(
                    f"Local Ollama cluster concurrency limit ({self._max_concurrency}) reached."
                )
            return True
        except OllamaOverloadedError:
            raise
        except Exception as exc:
            logger.debug("Ollama Redis concurrency slot fallback to local semaphore: %s", exc)
            return False

    async def _release_cluster_slot(self) -> None:
        try:
            redis: Any = get_redis_client()
            await redis.eval(_RELEASE_SLOT_LUA, 1, _OLLAMA_INFLIGHT_KEY)
        except Exception:
            pass

    @staticmethod
    def _build_messages(
        user_content: str | None = None,
        messages: list[ChatMessage] | None = None,
        system_instruction: str | None = None,
    ) -> list[dict[str, str]]:
        out: list[dict[str, str]] = []
        if system_instruction and system_instruction.strip():
            out.append({"role": "system", "content": system_instruction.strip()})
        if messages:
            # Keep most recent turns compact for small 3B context window
            for msg in messages[-10:]:
                role = "assistant" if msg.role == "model" else msg.role
                if role not in {"system", "user", "assistant"}:
                    role = "user"
                out.append({"role": role, "content": msg.content})
        elif user_content is not None:
            out.append({"role": "user", "content": user_content})
        return out

    @staticmethod
    def _build_structured_system_prompt(
        response_schema: type[ModelT],
        system_instruction: str | None,
    ) -> str:
        schema_json = json.dumps(response_schema.model_json_schema(), ensure_ascii=False)
        guide = (
            "Respond ONLY with a valid JSON object matching this JSON Schema "
            "(no markdown fences, no commentary):\n"
            f"{schema_json}"
        )
        return f"{system_instruction.strip()}\n\n{guide}" if system_instruction else guide

    @staticmethod
    def _strip_json_fences(raw_text: str) -> str:
        cleaned = raw_text.strip()
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            cleaned = "\n".join(lines).strip()
        return cleaned

    @classmethod
    def _validate_structured_output(
        cls, raw_text: str, response_schema: type[ModelT]
    ) -> ModelT:
        clean_text = cls._strip_json_fences(raw_text)
        try:
            return response_schema.model_validate_json(clean_text)
        except Exception:
            from app.core.prompts import sanitize_json_latex_escapes

            fixed_text = sanitize_json_latex_escapes(clean_text)
            return response_schema.model_validate_json(fixed_text)

    def _parse_response(
        self,
        data: dict[str, Any],
        *,
        fallback_reason: str = "cloud_outage",
    ) -> GeminiResponse:
        from app.providers.gemini_adapter import GeminiResponse
        from app.providers.usage_logger import record_last_llm_usage

        message = data.get("message") or {}
        text = str(message.get("content") or data.get("response") or "")
        model_used = str(data.get("model") or self._model)
        prompt_tokens = max(0, int(data.get("prompt_eval_count") or 0))
        completion_tokens = max(0, int(data.get("eval_count") or 0))
        total_tokens = prompt_tokens + completion_tokens
        record_last_llm_usage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            model_name=model_used,
            provider_used="ollama",
            fallback_reason=fallback_reason,
        )
        return GeminiResponse(
            text=text,
            model=model_used,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            finish_reason=str(data.get("done_reason") or "stop"),
            provider_used="ollama",
            fallback_reason=fallback_reason,
        )

    async def _apost(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.is_configured:
            raise OllamaUnavailableError("Local Ollama is disabled or not configured.")

        sem = self._get_async_semaphore()
        try:
            await asyncio.wait_for(sem.acquire(), timeout=0.1)
        except TimeoutError as exc:
            raise OllamaOverloadedError(
                f"Local Ollama local concurrency limit ({self._max_concurrency}) reached."
            ) from exc

        acquired_cluster = False
        try:
            acquired_cluster = await self._acquire_cluster_slot()
            url = f"{self._base_url}/api/chat"
            client = get_shared_http_client()
            try:
                resp = await client.post(url, json=payload, timeout=self._timeout)
            except httpx.TimeoutException as exc:
                raise OllamaTimeoutError(
                    f"Local Ollama timed out after {self._timeout:.0f}s."
                ) from exc
            except httpx.HTTPError as exc:
                raise OllamaUnavailableError(
                    f"Local Ollama unreachable: {type(exc).__name__}"
                ) from exc

            if resp.status_code >= 500:
                raise OllamaUnavailableError(
                    f"Local Ollama server error (HTTP {resp.status_code}).",
                    status_code=resp.status_code,
                )
            if resp.status_code >= 400:
                raise OllamaAdapterError(
                    f"Local Ollama request error (HTTP {resp.status_code}).",
                    status_code=resp.status_code,
                )
            try:
                return resp.json()
            except ValueError as exc:
                raise OllamaAdapterError("Local Ollama returned invalid JSON.") from exc
        finally:
            if acquired_cluster:
                await self._release_cluster_slot()
            sem.release()

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.is_configured:
            raise OllamaUnavailableError("Local Ollama is disabled or not configured.")
        if not self._sync_sem.acquire(blocking=False):
            raise OllamaOverloadedError(
                f"Local Ollama sync concurrency limit ({self._max_concurrency}) reached."
            )
        try:
            url = f"{self._base_url}/api/chat"
            try:
                with httpx.Client(timeout=self._timeout) as client:
                    resp = client.post(url, json=payload)
            except httpx.TimeoutException as exc:
                raise OllamaTimeoutError(
                    f"Local Ollama timed out after {self._timeout:.0f}s."
                ) from exc
            except httpx.HTTPError as exc:
                raise OllamaUnavailableError(
                    f"Local Ollama unreachable: {type(exc).__name__}"
                ) from exc

            if resp.status_code >= 500:
                raise OllamaUnavailableError(
                    f"Local Ollama server error (HTTP {resp.status_code}).",
                    status_code=resp.status_code,
                )
            if resp.status_code >= 400:
                raise OllamaAdapterError(
                    f"Local Ollama request error (HTTP {resp.status_code}).",
                    status_code=resp.status_code,
                )
            try:
                return resp.json()
            except ValueError as exc:
                raise OllamaAdapterError("Local Ollama returned invalid JSON.") from exc
        finally:
            self._sync_sem.release()

    async def ahealth_check(self) -> bool:
        """Return True when Ollama endpoint responds to `/api/tags`."""
        if not self.is_configured:
            return False
        try:
            client = get_shared_http_client()
            resp = await client.get(f"{self._base_url}/api/tags", timeout=3.0)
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
        compact_prompt, compact_sys = compact_prompt_for_ollama(prompt, system_instruction)
        options: dict[str, Any] = {"temperature": temperature}
        if max_output_tokens is not None:
            options["num_predict"] = max(64, int(max_output_tokens))
        payload = {
            "model": self._model,
            "messages": self._build_messages(
                user_content=compact_prompt,
                system_instruction=compact_sys,
            ),
            "stream": False,
            "options": options,
        }
        data = await self._apost(payload)
        return self._parse_response(data, fallback_reason=fallback_reason)

    def generate_text(
        self,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 0.7,
        max_output_tokens: int | None = None,
        *,
        fallback_reason: str = "cloud_outage",
    ) -> GeminiResponse:
        compact_prompt, compact_sys = compact_prompt_for_ollama(prompt, system_instruction)
        options: dict[str, Any] = {"temperature": temperature}
        if max_output_tokens is not None:
            options["num_predict"] = max(64, int(max_output_tokens))
        payload = {
            "model": self._model,
            "messages": self._build_messages(
                user_content=compact_prompt,
                system_instruction=compact_sys,
            ),
            "stream": False,
            "options": options,
        }
        data = self._post(payload)
        return self._parse_response(data, fallback_reason=fallback_reason)

    async def agenerate_chat(
        self,
        messages: list[ChatMessage],
        system_instruction: str | None = None,
        temperature: float = 0.7,
        *,
        fallback_reason: str = "cloud_outage",
    ) -> GeminiResponse:
        _, compact_sys = compact_prompt_for_ollama("", system_instruction)
        payload = {
            "model": self._model,
            "messages": self._build_messages(
                messages=messages,
                system_instruction=compact_sys,
            ),
            "stream": False,
            "options": {"temperature": temperature},
        }
        data = await self._apost(payload)
        return self._parse_response(data, fallback_reason=fallback_reason)

    def generate_chat(
        self,
        messages: list[ChatMessage],
        system_instruction: str | None = None,
        temperature: float = 0.7,
        *,
        fallback_reason: str = "cloud_outage",
    ) -> GeminiResponse:
        _, compact_sys = compact_prompt_for_ollama("", system_instruction)
        payload = {
            "model": self._model,
            "messages": self._build_messages(
                messages=messages,
                system_instruction=compact_sys,
            ),
            "stream": False,
            "options": {"temperature": temperature},
        }
        data = self._post(payload)
        return self._parse_response(data, fallback_reason=fallback_reason)

    async def agenerate_structured(
        self,
        prompt: str,
        response_schema: type[ModelT],
        system_instruction: str | None = None,
        temperature: float = 0.2,
        *,
        fallback_reason: str = "cloud_outage",
    ) -> ModelT:
        compact_prompt, compact_sys = compact_prompt_for_ollama(prompt, system_instruction)
        structured_sys = self._build_structured_system_prompt(response_schema, compact_sys)
        payload = {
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
        compact_prompt, compact_sys = compact_prompt_for_ollama(prompt, system_instruction)
        structured_sys = self._build_structured_system_prompt(response_schema, compact_sys)
        payload = {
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
        return self._validate_structured_output(parsed.text, response_schema)


__all__ = [
    "OllamaAdapter",
    "OllamaAdapterError",
    "OllamaOverloadedError",
    "OllamaTimeoutError",
    "OllamaUnavailableError",
    "compact_prompt_for_ollama",
]

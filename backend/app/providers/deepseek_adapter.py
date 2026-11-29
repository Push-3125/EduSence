"""DeepSeek OpenAI-compatible LLM adapter used as secondary AI provider."""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any, TypeVar

import httpx
from pydantic import BaseModel

from app.core.config import settings

if TYPE_CHECKING:
    from app.providers.gemini_adapter import ChatMessage, GeminiResponse

ModelT = TypeVar("ModelT", bound=BaseModel)

logger = logging.getLogger("edusense.providers.deepseek")


class DeepSeekAdapterError(Exception):
    """Raised when a DeepSeek API call fails."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        is_timeout: bool = False,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.is_timeout = is_timeout


class DeepSeekAdapter:
    """Async and sync client for DeepSeek chat completions API."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout_seconds: float | None = None,
    ) -> None:
        self._api_key = (api_key if api_key is not None else settings.deepseek_api_key) or ""
        self._base_url = (
            (base_url if base_url is not None else settings.deepseek_base_url)
            or "https://api.deepseek.com"
        ).rstrip("/")
        self._model = (model if model is not None else settings.deepseek_model) or "deepseek-chat"
        self._timeout = float(
            timeout_seconds
            if timeout_seconds is not None
            else getattr(settings, "cloud_llm_timeout_seconds", 20.0)
        )

    @property
    def is_configured(self) -> bool:
        """Return True when DeepSeek fallback is enabled and an API key is present."""
        return bool(getattr(settings, "deepseek_enabled", True) and self._api_key.strip())

    @property
    def model(self) -> str:
        """Return configured DeepSeek model name."""
        return self._model

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key.strip()}",
            "Content-Type": "application/json",
        }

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
            for msg in messages:
                role = "assistant" if msg.role == "model" else msg.role
                if role not in {"system", "user", "assistant"}:
                    role = "user"
                out.append({"role": role, "content": msg.content})
        elif user_content is not None:
            out.append({"role": "user", "content": user_content})
        return out

    def _parse_response(self, data: dict[str, Any]) -> GeminiResponse:
        from app.providers.gemini_adapter import GeminiResponse
        from app.providers.usage_logger import record_last_llm_usage

        choices = data.get("choices") or []
        first = choices[0] if choices else {}
        message = first.get("message") or {}
        text = str(message.get("content") or "")
        finish_reason = first.get("finish_reason")
        usage = data.get("usage") or {}
        model_used = str(data.get("model") or self._model)
        prompt_tokens = int(usage.get("prompt_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or 0)
        raw_total = int(usage.get("total_tokens") or (prompt_tokens + completion_tokens))
        if raw_total > prompt_tokens + completion_tokens:
            completion_tokens += raw_total - (prompt_tokens + completion_tokens)
        total_tokens = prompt_tokens + completion_tokens
        record_last_llm_usage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            model_name=model_used,
            provider_used="deepseek",
        )
        return GeminiResponse(
            text=text,
            model=model_used,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            finish_reason=str(finish_reason) if finish_reason is not None else None,
            provider_used="deepseek",
            fallback_reason="none",
        )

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

    @staticmethod
    def _build_structured_system_prompt(
        response_schema: type[ModelT],
        system_instruction: str | None,
    ) -> str:
        schema_json = json.dumps(response_schema.model_json_schema(), ensure_ascii=False)
        schema_guide = (
            "Respond ONLY with a valid JSON object matching this JSON Schema:\n"
            f"{schema_json}"
        )
        if system_instruction and system_instruction.strip():
            return f"{system_instruction.strip()}\n\n{schema_guide}"
        return schema_guide

    async def _apost(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.is_configured:
            raise DeepSeekAdapterError("DeepSeek API is not configured.")
        url = f"{self._base_url}/chat/completions"
        from app.clients.redis_client import get_shared_http_client

        try:
            client = get_shared_http_client()
            resp = await client.post(
                url,
                headers=self._headers(),
                json=payload,
                timeout=self._timeout,
            )
        except httpx.TimeoutException as exc:
            raise DeepSeekAdapterError(
                f"DeepSeek request timed out: {type(exc).__name__}",
                is_timeout=True,
            ) from exc
        except httpx.HTTPError as exc:
            raise DeepSeekAdapterError(f"DeepSeek network error: {type(exc).__name__}") from exc

        if resp.status_code >= 400:
            raise DeepSeekAdapterError(
                f"DeepSeek API error (HTTP {resp.status_code}).",
                status_code=resp.status_code,
            )
        try:
            return resp.json()
        except ValueError as exc:
            raise DeepSeekAdapterError("DeepSeek returned invalid JSON.") from exc

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.is_configured:
            raise DeepSeekAdapterError("DeepSeek API is not configured.")
        url = f"{self._base_url}/chat/completions"
        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.post(url, headers=self._headers(), json=payload)
        except httpx.TimeoutException as exc:
            raise DeepSeekAdapterError(
                f"DeepSeek request timed out: {type(exc).__name__}",
                is_timeout=True,
            ) from exc
        except httpx.HTTPError as exc:
            raise DeepSeekAdapterError(f"DeepSeek network error: {type(exc).__name__}") from exc

        if resp.status_code >= 400:
            raise DeepSeekAdapterError(
                f"DeepSeek API error (HTTP {resp.status_code}).",
                status_code=resp.status_code,
            )
        try:
            return resp.json()
        except ValueError as exc:
            raise DeepSeekAdapterError("DeepSeek returned invalid JSON.") from exc

    async def agenerate_text(
        self,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 0.7,
        max_output_tokens: int | None = None,
    ) -> GeminiResponse:
        """Asynchronously generate text using DeepSeek."""
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": self._build_messages(
                user_content=prompt,
                system_instruction=system_instruction,
            ),
            "temperature": temperature,
        }
        if max_output_tokens is not None:
            payload["max_tokens"] = max_output_tokens
        data = await self._apost(payload)
        return self._parse_response(data)

    def generate_text(
        self,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 0.7,
        max_output_tokens: int | None = None,
    ) -> GeminiResponse:
        """Synchronously generate text using DeepSeek."""
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": self._build_messages(
                user_content=prompt,
                system_instruction=system_instruction,
            ),
            "temperature": temperature,
        }
        if max_output_tokens is not None:
            payload["max_tokens"] = max_output_tokens
        data = self._post(payload)
        return self._parse_response(data)

    async def agenerate_chat(
        self,
        messages: list[ChatMessage],
        system_instruction: str | None = None,
        temperature: float = 0.7,
    ) -> GeminiResponse:
        """Asynchronously generate multi-turn chat response using DeepSeek."""
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": self._build_messages(
                messages=messages,
                system_instruction=system_instruction,
            ),
            "temperature": temperature,
        }
        data = await self._apost(payload)
        return self._parse_response(data)

    def generate_chat(
        self,
        messages: list[ChatMessage],
        system_instruction: str | None = None,
        temperature: float = 0.7,
    ) -> GeminiResponse:
        """Synchronously generate multi-turn chat response using DeepSeek."""
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": self._build_messages(
                messages=messages,
                system_instruction=system_instruction,
            ),
            "temperature": temperature,
        }
        data = self._post(payload)
        return self._parse_response(data)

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

    async def agenerate_structured(
        self,
        prompt: str,
        response_schema: type[ModelT],
        system_instruction: str | None = None,
        temperature: float = 0.2,
    ) -> ModelT:
        """Asynchronously generate structured JSON validated against response_schema."""
        sys_prompt = self._build_structured_system_prompt(response_schema, system_instruction)
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": self._build_messages(
                user_content=prompt,
                system_instruction=sys_prompt,
            ),
            "temperature": temperature,
            "response_format": {"type": "json_object"},
        }
        data = await self._apost(payload)
        parsed = self._parse_response(data)
        return self._validate_structured_output(parsed.text, response_schema)

    def generate_structured(
        self,
        prompt: str,
        response_schema: type[ModelT],
        system_instruction: str | None = None,
        temperature: float = 0.2,
    ) -> ModelT:
        """Synchronously generate structured JSON validated against response_schema."""
        sys_prompt = self._build_structured_system_prompt(response_schema, system_instruction)
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": self._build_messages(
                user_content=prompt,
                system_instruction=sys_prompt,
            ),
            "temperature": temperature,
            "response_format": {"type": "json_object"},
        }
        data = self._post(payload)
        parsed = self._parse_response(data)
        return self._validate_structured_output(parsed.text, response_schema)

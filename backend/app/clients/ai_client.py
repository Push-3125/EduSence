"""Internal HTTP Client & Remote Adapters for communicating with isolated EduSense AI Service.

Architecture Design v1.5 (§3.4, §4.2, §4.3.2 Figure 6 & 7):
- `API Backend` communicates with `AI Service` EXCLUSIVELY through this client layer
  over Internal REST (`X-Internal-Service-Token`, `X-Correlation-ID`).
- `API Backend` services NEVER import `app.providers.*` directly; they receive
  `RemoteLLMAdapter`, `RemoteEmbeddingAdapter`, `RemoteJevAdapter`, and
  `RemoteNotebookLMClient` via FastAPI dependency injection.
"""

from __future__ import annotations

import asyncio
import base64
import logging
import time
import uuid
from typing import Annotated, Any, Literal, TypeVar

import httpx
from fastapi import Depends
from pydantic import BaseModel

from app.core.ai_types import (
    GeminiResponse,
    JevGradingResult,
    NotebookLMAskResult,
    RetrievedChunk,
    RubricSpec,
    cosine_similarity,
    record_last_llm_usage,
)
from app.core.circuit_breaker import CircuitBreaker, CircuitBreakerOpenError
from app.core.config import Settings, settings
from app.core.errors import (
    AllAIProvidersUnavailableError,
    EmbeddingProviderError,
    GeminiAdapterError,
    GeminiCircuitOpenError,
    GeminiRateLimitError,
    GeminiTimeoutError,
    JevAdapterError,
    NotebookLMServiceError,
)
from app.core.logging import CORRELATION_ID_HEADER, get_correlation_id

logger = logging.getLogger("edusense.clients.ai")

INTERNAL_SERVICE_TOKEN_HEADER = "X-Internal-Service-Token"
_TRANSIENT_STATUS_CODES = frozenset({502, 503, 504})

ModelT = TypeVar("ModelT", bound=BaseModel)


class AIServiceClientError(RuntimeError):
    """Base error raised when calling the isolated AI Service fails."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class AIRequestClient:
    """Async REST client for calling `edusense-ai` internal endpoints."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        service_token: str | None = None,
        timeout_seconds: float | None = None,
        max_retries: int = 2,
        failure_threshold: int | None = None,
        recovery_seconds: int | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        app_settings: Settings | None = None,
    ) -> None:
        cfg = app_settings or settings
        self.base_url = (base_url or cfg.ai_service_url).rstrip("/")
        self.service_token = (
            service_token if service_token is not None else cfg.internal_ai_service_token
        )
        self.timeout_seconds = float(timeout_seconds or cfg.ai_service_timeout_seconds)
        self.max_retries = max(0, int(max_retries))
        self.failure_threshold = int(failure_threshold or cfg.circuit_breaker_failure_threshold)
        self.recovery_seconds = int(recovery_seconds or cfg.circuit_breaker_recovery_seconds)
        self._transport = transport
        self._client: httpx.AsyncClient | None = None
        self._breaker = CircuitBreaker(
            failure_threshold=self.failure_threshold,
            recovery_timeout=float(self.recovery_seconds),
            half_open_success_threshold=1,
            name="ai_service_client",
            use_redis=False,
        )

    def _get_http_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=httpx.Timeout(self.timeout_seconds),
                transport=self._transport,
            )
        return self._client

    async def aclose(self) -> None:
        """Close the underlying pooled HTTP client."""
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    def _check_circuit(self) -> None:
        try:
            self._breaker._before_call()
        except CircuitBreakerOpenError as exc:
            remaining = float(exc.retry_after or 1.0)
            raise GeminiCircuitOpenError(
                f"AI Service circuit breaker OPEN; retry after {remaining:.1f}s.",
                retry_after=remaining,
            ) from exc

    def _record_success(self) -> None:
        self._breaker._on_success()

    def _record_failure(self) -> None:
        self._breaker._on_failure()

    def _build_headers(self) -> dict[str, str]:
        headers: dict[str, str] = {
            "Content-Type": "application/json",
            INTERNAL_SERVICE_TOKEN_HEADER: self.service_token,
        }
        cid = get_correlation_id()
        if cid:
            headers[CORRELATION_ID_HEADER] = cid
        return headers

    async def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        self._check_circuit()
        client = self._get_http_client()
        last_exc: Exception | None = None

        for attempt in range(self.max_retries + 1):
            try:
                response = await client.post(
                    path,
                    json=payload,
                    headers=self._build_headers(),
                )
            except httpx.TimeoutException as exc:
                last_exc = exc
                self._record_failure()
                if attempt < self.max_retries:
                    await asyncio.sleep(0.4 * (2**attempt))
                    continue
                raise GeminiTimeoutError(f"AI Service timed out on {path}: {exc}") from exc
            except httpx.HTTPError as exc:
                last_exc = exc
                self._record_failure()
                if attempt < self.max_retries:
                    await asyncio.sleep(0.4 * (2**attempt))
                    continue
                raise AllAIProvidersUnavailableError(
                    f"AI Service unreachable on {path}: {exc}"
                ) from exc

            if response.status_code in _TRANSIENT_STATUS_CODES:
                self._record_failure()
                if attempt < self.max_retries:
                    await asyncio.sleep(0.4 * (2**attempt))
                    continue
                raise AllAIProvidersUnavailableError(
                    f"AI Service returned transient HTTP {response.status_code} on {path}."
                )

            if response.status_code == 429:
                raise GeminiRateLimitError(
                    f"AI Service rate/quota limit exceeded on {path}: {response.text[:300]}"
                )

            if response.status_code >= 400:
                raise AIServiceClientError(
                    f"AI Service error {response.status_code} on {path}: {response.text[:300]}",
                    status_code=response.status_code,
                )

            self._record_success()
            data = response.json()
            return data if isinstance(data, dict) else {"result": data}

        raise AIServiceClientError(f"AI Service call failed on {path}: {last_exc}")

    async def rag_answer(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Invoke `/internal/v1/rag/answer` (full C4 Level 4 RAG pipeline) on AI Service."""
        return await self._post("/internal/v1/rag/answer", payload)

    async def generate(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Invoke `/internal/v1/generate` (text, structured JSON, chat, image OCR) on AI Service."""
        return await self._post("/internal/v1/generate", payload)

    async def chat_reply(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Invoke `/internal/v1/chat` on the isolated AI Service."""
        return await self._post("/internal/v1/chat", payload)

    async def embed_texts(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Invoke `/internal/v1/embed` on the isolated AI Service."""
        return await self._post("/internal/v1/embed", payload)

    async def summarize(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Invoke `/internal/v1/summarize` on the isolated AI Service."""
        return await self._post("/internal/v1/summarize", payload)

    async def generate_questions(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Invoke `/internal/v1/generate-questions` on the isolated AI Service."""
        return await self._post("/internal/v1/generate-questions", payload)

    async def generate_study_plan(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Invoke `/internal/v1/study-plan` on the isolated AI Service."""
        return await self._post("/internal/v1/study-plan", payload)

    async def grade_answer(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Invoke `/internal/v1/grade` on the isolated AI Service."""
        return await self._post("/internal/v1/grade", payload)

    async def jev_filter(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Invoke `/internal/v1/jev/filter` on the isolated AI Service."""
        return await self._post("/internal/v1/jev/filter", payload)

    async def jev_grade(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Invoke `/internal/v1/jev/grade` on the isolated AI Service."""
        return await self._post("/internal/v1/jev/grade", payload)

    async def notebooklm_ask(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Invoke `/internal/v1/notebooklm/ask` on the isolated AI Service."""
        return await self._post("/internal/v1/notebooklm/ask", payload)

    async def notebooklm_create(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._post("/internal/v1/notebooklm/create", payload)

    async def notebooklm_add_source(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._post("/internal/v1/notebooklm/add-source", payload)

    async def notebooklm_delete_source(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._post("/internal/v1/notebooklm/delete-source", payload)

    async def notebooklm_delete_notebook(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._post("/internal/v1/notebooklm/delete-notebook", payload)


# ---------------------------------------------------------------------------
# Remote Client Adapters (Injected into API Backend Services)
# ---------------------------------------------------------------------------


class RemoteLLMAdapter:
    """API Backend adapter delegating all LLM calls to `edusense-ai` over Internal REST."""

    def __init__(self, ai_client: AIRequestClient | None = None) -> None:
        self._ai_client = ai_client or get_ai_client()
        self.model: str = (
            settings.deepseek_model
            if settings.llm_primary_provider.strip().lower() == "deepseek"
            and settings.deepseek_enabled
            else settings.gemini_model
        )

    @staticmethod
    def _record_usage(data: dict[str, Any]) -> None:
        raw_calls = data.get("usage_calls")
        if isinstance(raw_calls, list) and raw_calls:
            for item in raw_calls:
                if not isinstance(item, dict):
                    continue
                record_last_llm_usage(
                    prompt_tokens=int(item.get("prompt_tokens", 0) or 0),
                    completion_tokens=int(item.get("completion_tokens", 0) or 0),
                    total_tokens=int(item.get("total_tokens", 0) or 0),
                    prompt_cache_hit_tokens=int(item.get("prompt_cache_hit_tokens", 0) or 0),
                    prompt_cache_miss_tokens=int(item.get("prompt_cache_miss_tokens", 0) or 0),
                    model_name=str(item.get("model_name") or data.get("model") or ""),
                    provider_used=str(
                        item.get("provider_used") or data.get("provider_used") or "google"
                    ),
                    fallback_reason=str(
                        item.get("fallback_reason") or data.get("fallback_reason") or "none"
                    ),
                )
            return

        record_last_llm_usage(
            prompt_tokens=int(data.get("prompt_tokens", 0) or 0),
            completion_tokens=int(data.get("completion_tokens", 0) or 0),
            total_tokens=int(data.get("total_tokens", 0) or 0),
            prompt_cache_hit_tokens=int(data.get("prompt_cache_hit_tokens", 0) or 0),
            prompt_cache_miss_tokens=int(data.get("prompt_cache_miss_tokens", 0) or 0),
            model_name=str(data.get("model") or ""),
            provider_used=str(data.get("provider_used") or "google"),
            fallback_reason=str(data.get("fallback_reason") or "none"),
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
        if not prompt or not prompt.strip():
            raise GeminiAdapterError("Prompt cannot be empty.")
        data = await self._ai_client.generate(
            {
                "mode": "text",
                "prompt": prompt,
                "system_instruction": system_instruction,
                "temperature": temperature,
                "max_output_tokens": max_output_tokens,
                "route_to_ollama": route_to_ollama,
                "fallback_reason": fallback_reason,
            }
        )
        self._record_usage(data)
        return GeminiResponse(
            text=str(data.get("text") or ""),
            model=str(data.get("model") or self.model),
            prompt_tokens=int(data.get("prompt_tokens", 0) or 0),
            completion_tokens=int(data.get("completion_tokens", 0) or 0),
            total_tokens=int(data.get("total_tokens", 0) or 0),
            finish_reason=data.get("finish_reason"),
            provider_used=str(data.get("provider_used") or "google"),
            fallback_reason=str(data.get("fallback_reason") or "none"),
            prompt_cache_hit_tokens=int(data.get("prompt_cache_hit_tokens", 0) or 0),
            prompt_cache_miss_tokens=int(data.get("prompt_cache_miss_tokens", 0) or 0),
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
        if not prompt or not prompt.strip():
            raise GeminiAdapterError("Prompt cannot be empty.")
        data = await self._ai_client.generate(
            {
                "mode": "structured",
                "prompt": prompt,
                "system_instruction": system_instruction,
                "temperature": temperature,
                "json_schema": response_schema.model_json_schema(),
                "route_to_ollama": route_to_ollama,
                "fallback_reason": fallback_reason,
            }
        )
        self._record_usage(data)
        parsed = data.get("parsed")
        if parsed is None:
            raise GeminiAdapterError("AI Service returned empty structured payload.")
        return response_schema.model_validate(parsed)

    async def agenerate_chat(
        self,
        messages: list[Any],
        system_instruction: str | None = None,
        temperature: float = 0.7,
        *,
        route_to_ollama: bool = False,
        fallback_reason: str = "none",
    ) -> GeminiResponse:
        if not messages:
            raise GeminiAdapterError("Chat messages list cannot be empty.")
        serialized_msgs = [
            {
                "role": getattr(m, "role", m.get("role", "user") if isinstance(m, dict) else "user"),
                "content": getattr(m, "content", m.get("content", "") if isinstance(m, dict) else str(m)),
            }
            for m in messages
        ]
        data = await self._ai_client.generate(
            {
                "mode": "chat",
                "messages": serialized_msgs,
                "system_instruction": system_instruction,
                "temperature": temperature,
                "route_to_ollama": route_to_ollama,
                "fallback_reason": fallback_reason,
            }
        )
        self._record_usage(data)
        return GeminiResponse(
            text=str(data.get("text") or ""),
            model=str(data.get("model") or self.model),
            prompt_tokens=int(data.get("prompt_tokens", 0) or 0),
            completion_tokens=int(data.get("completion_tokens", 0) or 0),
            total_tokens=int(data.get("total_tokens", 0) or 0),
            finish_reason=data.get("finish_reason"),
            provider_used=str(data.get("provider_used") or "google"),
            fallback_reason=str(data.get("fallback_reason") or "none"),
            prompt_cache_hit_tokens=int(data.get("prompt_cache_hit_tokens", 0) or 0),
            prompt_cache_miss_tokens=int(data.get("prompt_cache_miss_tokens", 0) or 0),
        )

    async def aextract_text_from_image(
        self,
        image_bytes: bytes,
        mime_type: str = "image/png",
        prompt: str | None = None,
    ) -> str:
        encoded = base64.b64encode(image_bytes).decode("ascii")
        data = await self._ai_client.generate(
            {
                "mode": "image_ocr",
                "image_base64": encoded,
                "mime_type": mime_type,
                "prompt": prompt or "",
            }
        )
        return str(data.get("text") or "")

    def extract_text_from_image(
        self,
        image_bytes: bytes,
        mime_type: str,
        prompt: str | None = None,
    ) -> str:
        """Synchronous wrapper calling AI Service `/internal/v1/generate` (image_ocr mode).

        Uses a dedicated synchronous `httpx.Client` (never shares an `httpx.AsyncClient`
        across event loops, P3.10 [H16]).
        """
        encoded = base64.b64encode(image_bytes).decode("ascii")
        payload = {
            "mode": "image_ocr",
            "image_base64": encoded,
            "mime_type": mime_type,
            "prompt": prompt or "",
            "enforce_quota": False,
        }
        headers = self._ai_client._build_headers()

        # In production (no custom ASGI async transport), use a clean synchronous httpx.Client.
        if self._ai_client._transport is None:
            with httpx.Client(
                base_url=self._ai_client.base_url,
                timeout=httpx.Timeout(self._ai_client.timeout_seconds),
            ) as sync_client:
                resp = sync_client.post("/internal/v1/generate", json=payload, headers=headers)
                resp.raise_for_status()
                data = resp.json()
                return str(data.get("text") or "")

        # In-process ASGI test transport fallback: create an isolated short-lived AsyncClient
        # inside the temporary loop so the parent loop's AsyncClient is never touched cross-loop.
        async def _isolated_asgi_call() -> str:
            async with httpx.AsyncClient(
                base_url=self._ai_client.base_url,
                timeout=httpx.Timeout(self._ai_client.timeout_seconds),
                transport=self._ai_client._transport,
            ) as temp_client:
                resp = await temp_client.post("/internal/v1/generate", json=payload, headers=headers)
                resp.raise_for_status()
                data = resp.json()
                return str(data.get("text") or "")

        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running and running.is_running():
            from concurrent.futures import ThreadPoolExecutor

            with ThreadPoolExecutor(max_workers=1) as ex:
                return ex.submit(lambda: asyncio.run(_isolated_asgi_call())).result()
        return asyncio.run(_isolated_asgi_call())


class RemoteEmbeddingAdapter:
    """API Backend adapter delegating all dense embedding calls to `edusense-ai`."""

    def __init__(self, ai_client: AIRequestClient | None = None) -> None:
        self._ai_client = ai_client or get_ai_client()
        self.model: str = settings.embedding_model
        self.dimension: int = int(settings.embedding_dimension)

    async def aembed_batch(
        self,
        texts: list[str],
        *,
        input_type: Literal["query", "passage"] = "passage",
    ) -> list[list[float]]:
        if not texts:
            return []
        try:
            data = await self._ai_client.embed_texts(
                {"texts": list(texts), "input_type": input_type}
            )
            vectors = data.get("embeddings") or []
            return [[float(x) for x in vec] for vec in vectors]
        except Exception as exc:
            raise EmbeddingProviderError(f"Remote AI Service embedding failed: {exc}") from exc

    async def aembed_text(
        self,
        text: str,
        *,
        input_type: Literal["query", "passage"] = "passage",
    ) -> list[float]:
        vectors = await self.aembed_batch([text], input_type=input_type)
        if not vectors:
            raise EmbeddingProviderError("Remote AI Service returned empty embedding vector.")
        return vectors[0]

    async def aembed_query(self, query: str) -> list[float]:
        return await self.aembed_text(query, input_type="query")

    async def aembed_passages(self, passages: list[str]) -> list[list[float]]:
        return await self.aembed_batch(passages, input_type="passage")

    async def acompute_similarity(self, text_a: str, text_b: str) -> float:
        if not (text_a or "").strip() or not (text_b or "").strip():
            return 0.0
        vectors = await self.aembed_passages([text_a, text_b])
        if len(vectors) < 2:
            return 0.0
        return max(0.0, cosine_similarity(vectors[0], vectors[1]))


class RemoteJevAdapter:
    """API Backend adapter delegating Jev AI filtering and rubric grading to `edusense-ai`."""

    def __init__(self, ai_client: AIRequestClient | None = None) -> None:
        self._ai_client = ai_client or get_ai_client()

    def is_configured(self) -> bool:
        return bool(settings.jev_enabled and settings.jev_api_key and settings.jev_api_key.strip())

    @staticmethod
    def _serialize_chunk(c: RetrievedChunk) -> dict[str, Any]:
        return {
            "chunk_id": str(c.chunk_id),
            "document_id": str(c.document_id),
            "document_title": c.document_title,
            "chunk_index": c.chunk_index,
            "page_number": c.page_number,
            "content": c.content,
            "similarity_score": c.similarity_score,
        }

    async def filter_relevant_chunks(
        self,
        question: str,
        reference_answer: str,
        chunks: list[RetrievedChunk],
    ) -> list[RetrievedChunk]:
        if not chunks:
            return []
        try:
            data = await self._ai_client.jev_filter(
                {
                    "question": question,
                    "reference_answer": reference_answer,
                    "chunks": [self._serialize_chunk(c) for c in chunks],
                }
            )
            return [
                RetrievedChunk(
                    chunk_id=uuid.UUID(str(item["chunk_id"])),
                    document_id=uuid.UUID(str(item["document_id"])),
                    document_title=str(item.get("document_title") or "Document"),
                    chunk_index=int(item.get("chunk_index", 0)),
                    page_number=item.get("page_number"),
                    content=str(item.get("content") or ""),
                    similarity_score=float(item.get("similarity_score", 0.0)),
                )
                for item in (data.get("chunks") or [])
            ]
        except Exception as exc:
            raise JevAdapterError(f"Remote Jev chunk filter failed: {exc}") from exc

    async def grade_rubric(
        self,
        question: str,
        reference_answer: str,
        contexts: list[str],
        student_answer: str,
        criteria: list[RubricSpec],
    ) -> JevGradingResult:
        try:
            data = await self._ai_client.jev_grade(
                {
                    "question": question,
                    "reference_answer": reference_answer,
                    "contexts": list(contexts),
                    "student_answer": student_answer,
                    "criteria": [c.model_dump() for c in criteria],
                }
            )
            return JevGradingResult.model_validate(data)
        except Exception as exc:
            raise JevAdapterError(f"Remote Jev rubric grading failed: {exc}") from exc


class RemoteNotebookLMClient:
    """API Backend adapter delegating NotebookLM fallback asks to `edusense-ai`."""

    def __init__(self, ai_client: AIRequestClient | None = None) -> None:
        self._ai_client = ai_client or get_ai_client()
        self._circuit_open_until: float | None = None

    def open_circuit(self, reason: str = "") -> None:
        logger.warning("RemoteNotebookLMClient circuit marked open (%s).", reason)
        self._circuit_open_until = time.monotonic() + float(
            getattr(settings, "notebooklm_circuit_breaker_timeout_seconds", 240)
        )

    async def ask(
        self,
        *,
        notebook_id: str,
        query: str,
        history_context: str = "",
    ) -> NotebookLMAskResult:
        if self._circuit_open_until is not None and time.monotonic() < self._circuit_open_until:
            raise NotebookLMServiceError("NotebookLM fallback circuit is open.")
        try:
            data = await self._ai_client.notebooklm_ask(
                {
                    "notebook_id": notebook_id,
                    "query": query,
                    "history_context": history_context,
                }
            )
            return NotebookLMAskResult(
                text=str(data.get("text") or ""),
                notebook_id=str(data.get("notebook_id") or notebook_id),
                references=list(data.get("references") or []),
            )
        except Exception as exc:
            raise NotebookLMServiceError(f"Remote NotebookLM ask failed: {exc}") from exc

    async def create_notebook(self, title: str) -> str:
        try:
            data = await self._ai_client.notebooklm_create({"title": title})
            return str(data.get("notebook_id") or "")
        except Exception as exc:
            raise NotebookLMServiceError(f"Remote NotebookLM create failed: {exc}") from exc

    async def add_text_source(self, *, notebook_id: str, title: str, content: str) -> str:
        try:
            data = await self._ai_client.notebooklm_add_source(
                {"notebook_id": notebook_id, "title": title, "content": content}
            )
            return str(data.get("source_id") or "")
        except Exception as exc:
            raise NotebookLMServiceError(f"Remote NotebookLM add_source failed: {exc}") from exc

    async def delete_source(self, *, notebook_id: str, source_id: str) -> None:
        try:
            await self._ai_client.notebooklm_delete_source(
                {"notebook_id": notebook_id, "source_id": source_id}
            )
        except Exception as exc:
            raise NotebookLMServiceError(f"Remote NotebookLM delete_source failed: {exc}") from exc

    async def delete_notebook(self, notebook_id: str) -> None:
        try:
            await self._ai_client.notebooklm_delete_notebook({"notebook_id": notebook_id})
        except Exception as exc:
            raise NotebookLMServiceError(f"Remote NotebookLM delete_notebook failed: {exc}") from exc


# ---------------------------------------------------------------------------
# Singleton Management & FastAPI Dependencies
# ---------------------------------------------------------------------------

_default_ai_client: AIRequestClient | None = None
_default_notebooklm_client: RemoteNotebookLMClient | None = None


def get_ai_client() -> AIRequestClient:
    """FastAPI dependency returning AIRequestClient singleton."""
    global _default_ai_client
    if _default_ai_client is None:
        _default_ai_client = AIRequestClient()
    return _default_ai_client


def set_ai_client(client: AIRequestClient | None) -> None:
    """Override AIRequestClient singleton (primarily for testing with ASGITransport)."""
    global _default_ai_client, _default_notebooklm_client
    _default_ai_client = client
    _default_notebooklm_client = None


async def close_ai_client() -> None:
    """Gracefully close pooled HTTP client during API Backend shutdown."""
    global _default_ai_client, _default_notebooklm_client
    if _default_ai_client is not None:
        await _default_ai_client.aclose()
        _default_ai_client = None
    _default_notebooklm_client = None


def get_llm_client(
    ai_client: Annotated[AIRequestClient, Depends(get_ai_client)],
) -> RemoteLLMAdapter:
    """FastAPI dependency injecting RemoteLLMAdapter bound to AIRequestClient."""
    return RemoteLLMAdapter(ai_client=ai_client)


def get_embedding_client(
    ai_client: Annotated[AIRequestClient, Depends(get_ai_client)],
) -> RemoteEmbeddingAdapter:
    """FastAPI dependency injecting RemoteEmbeddingAdapter bound to AIRequestClient."""
    return RemoteEmbeddingAdapter(ai_client=ai_client)


def get_jev_client(
    ai_client: Annotated[AIRequestClient, Depends(get_ai_client)],
) -> RemoteJevAdapter:
    """FastAPI dependency injecting RemoteJevAdapter bound to AIRequestClient."""
    return RemoteJevAdapter(ai_client=ai_client)


def get_notebooklm_client(
    ai_client: Annotated[AIRequestClient, Depends(get_ai_client)],
) -> RemoteNotebookLMClient:
    """FastAPI dependency returning singleton RemoteNotebookLMClient so circuit state persists."""
    global _default_notebooklm_client
    if _default_notebooklm_client is None or _default_notebooklm_client._ai_client is not ai_client:
        _default_notebooklm_client = RemoteNotebookLMClient(ai_client=ai_client)
    return _default_notebooklm_client


__all__ = [
    "AIRequestClient",
    "AIServiceClientError",
    "INTERNAL_SERVICE_TOKEN_HEADER",
    "RemoteEmbeddingAdapter",
    "RemoteJevAdapter",
    "RemoteLLMAdapter",
    "RemoteNotebookLMClient",
    "close_ai_client",
    "get_ai_client",
    "get_embedding_client",
    "get_jev_client",
    "get_llm_client",
    "get_notebooklm_client",
    "set_ai_client",
]

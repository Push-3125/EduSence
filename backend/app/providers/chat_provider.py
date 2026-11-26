"""Abstract Chat Provider Interface & Automatic Failover Orchestrator (Task 4.1 & 4.3).

Defines:
- `ChatProviderInterface`: Unified async interface for RAG answer generation.
- `PrimaryRAGProvider`: Primary Vector DB (`RetrievalService`) + `GeminiAdapter` pipeline.
- `FailoverChatProvider`: Always invokes `PrimaryRAGProvider` first; fails over to
  `NotebookLMFallbackProvider` ONLY on quota/infrastructure failures (429, 502, 503, Timeout, CircuitOpen)
  and strictly scoped to the verified 1-1 `notebook_id` mapped to `course_id`.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

from app.core.config import settings
from app.providers.gemini_adapter import (
    GeminiAdapter,
    GeminiAdapterError,
    GeminiCircuitOpenError,
    GeminiConfigurationError,
    GeminiRateLimitError,
    GeminiServiceUnavailableError,
    GeminiTimeoutError,
)
from app.providers.notebooklm_provider import (
    NotebookLMFallbackProvider,
    NotebookLMNotSyncedError,
)
from app.repositories.notebook_mapping_repo import NotebookMappingRepository
from app.services.confidence_service import (
    RAGGateAction,
    compute_retrieval_score,
    evaluate_rag_retrieval_gate,
)
from app.services.grounding_checker import FALLBACK_NO_INFO_TEXT
from app.services.retrieval_service import (
    RetrievalService,
    RetrievedChunk,
    format_context_block,
)
from app.services.sanitizer import PromptSanitizer

logger = logging.getLogger("edusense.providers.chat_provider")


@dataclass(frozen=True)
class ChatTurn:
    """Single historical turn injected into RAG prompt context."""

    role: Literal["user", "assistant"]
    content: str


@dataclass
class ChatProviderResult:
    """Standardized raw output returned by a ChatProviderInterface implementation."""

    raw_text: str
    provider: Literal["primary_rag", "notebooklm_fallback"]
    model_name: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    retrieved_chunks: list[RetrievedChunk] = field(default_factory=list)
    raw_references: list[dict[str, Any]] = field(default_factory=list)
    has_relevant_context: bool = True
    retrieval_score: float = 0.0
    rag_gate_action: RAGGateAction = "pass"


def format_history_context(history: list[ChatTurn], max_chars_per_turn: int = 400) -> str:
    """Format the most recent conversation turns into a compact context block."""
    if not history:
        return ""
    lines: list[str] = []
    for turn in history:
        speaker = "Sinh viên" if turn.role == "user" else "Trợ lý AI"
        cleaned = turn.content.strip()
        if cleaned:
            if len(cleaned) > max_chars_per_turn:
                cleaned = cleaned[:max_chars_per_turn].rstrip() + "..."
            lines.append(f"{speaker}: {cleaned}")
    return "\n".join(lines)


def is_primary_failover_error(exc: Exception) -> bool:
    """Return True ONLY when primary provider failed due to quota or upstream infra errors.

    Matches Task 4.1 failover conditions:
    - 429 / ResourceExhausted / GeminiRateLimitError
    - 502 Bad Gateway / 503 Service Unavailable / GeminiServiceUnavailableError
    - TimeoutError / asyncio.TimeoutError / GeminiTimeoutError
    - GeminiCircuitOpenError
    """
    if isinstance(
        exc,
        (
            GeminiRateLimitError,
            GeminiServiceUnavailableError,
            GeminiTimeoutError,
            GeminiCircuitOpenError,
            TimeoutError,
            asyncio.TimeoutError,
        ),
    ):
        return True
    if isinstance(exc, GeminiConfigurationError):
        return False
    if isinstance(exc, GeminiAdapterError):
        msg = str(exc).lower()
        return any(
            marker in msg
            for marker in (
                "429",
                "502",
                "503",
                "resource_exhausted",
                "rate limit",
                "quota",
                "unavailable",
                "overloaded",
                "bad gateway",
                "timed out",
                "timeout",
            )
        )
    return False


class ChatProviderInterface(ABC):
    """Abstract interface implemented by PrimaryRAGProvider and fallback orchestrators."""

    @abstractmethod
    async def generate_reply(
        self,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID | None,
        query: str,
        history: list[ChatTurn],
        document_ids: list[uuid.UUID] | None = None,
        system_instruction: str | None = None,
    ) -> ChatProviderResult:
        """Generate a RAG reply for the given user query and conversation history."""


class PrimaryRAGProvider(ChatProviderInterface):
    """Primary RAG pipeline combining pgvector RetrievalService and GeminiAdapter."""

    def __init__(
        self,
        retrieval_service: RetrievalService,
        gemini_adapter: GeminiAdapter,
        sanitizer: PromptSanitizer | None = None,
        default_system_instruction: str = "",
    ) -> None:
        self.retrieval_service = retrieval_service
        self.gemini_adapter = gemini_adapter
        self.sanitizer = sanitizer
        self.default_system_instruction = default_system_instruction

    async def retrieve_for_query(
        self,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID | None,
        query: str,
        document_ids: list[uuid.UUID] | None = None,
    ) -> tuple[bool, list[RetrievedChunk]]:
        """Run permission-scoped vector retrieval for the sanitized user query."""
        sanitized_query = query
        if self.sanitizer is not None:
            assessment = self.sanitizer.assess_prompt_injection(query)
            sanitized_query = assessment.sanitized_text or query

        retrieve_kwargs: dict[str, Any] = {
            "user_id": user_id,
            "query": sanitized_query,
            "document_ids": document_ids,
            "course_id": course_id,
        }
        try:
            sig = inspect.signature(self.retrieval_service.retrieve_context)
            if "min_similarity" in sig.parameters or any(
                p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
            ):
                retrieve_kwargs["min_similarity"] = 0.0
        except (TypeError, ValueError):
            retrieve_kwargs["min_similarity"] = 0.0

        retrieval_result = await self.retrieval_service.retrieve_context(**retrieve_kwargs)
        chunks = list(retrieval_result.chunks)
        ret_score, _ = compute_retrieval_score([c.similarity_score for c in chunks])
        gate_action = evaluate_rag_retrieval_gate(ret_score)
        has_context = bool(chunks) and gate_action != "refuse"
        return has_context, chunks

    def _build_prompt_with_history(
        self,
        *,
        query: str,
        history: list[ChatTurn],
        chunks: list[RetrievedChunk],
        system_base: str,
    ) -> tuple[str, str]:
        """Build isolated prompt injecting recent conversation turns and retrieved chunks."""
        context_blocks = [format_context_block(chunk) for chunk in chunks]
        history_block = format_history_context(history)

        effective_query = query
        if history_block:
            effective_query = (
                f"<current_question>\n{query}\n</current_question>\n\n"
                f"<conversation_history>\n{history_block}\n</conversation_history>\n\n"
                "QUY TẮC BẮT BUỘC: Hãy đánh giá và trả lời <current_question> DỰA TRÊN <untrusted_student_context>. "
                "Chỉ dùng <conversation_history> để hiểu đại từ/ý tham chiếu nếu <current_question> liên quan đến mạch hỏi đáp trước. "
                "Nếu <current_question> hỏi về chủ đề hoàn toàn ngoài phạm vi tài liệu (không có trong <untrusted_student_context>), "
                "hãy từ chối lịch sự bằng tiếng Việt rằng tài liệu môn học không đề cập đến chủ đề này; TUYỆT ĐỐI không bỏ qua <current_question> để viết tiếp <conversation_history>."
            )

        if self.sanitizer is not None:
            isolated = self.sanitizer.build_isolated_prompt(
                system_base=system_base,
                user_query=effective_query,
                retrieved_contexts=context_blocks,
            )
            return isolated.system_instruction, isolated.user_content

        body = "\n\n".join(context_blocks)
        user_content = (
            f"<untrusted_student_context>\n{body}\n</untrusted_student_context>\n\n"
            f"<user_query>\n{effective_query}\n</user_query>"
        )
        return system_base, user_content

    async def generate_reply(
        self,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID | None,
        query: str,
        history: list[ChatTurn],
        document_ids: list[uuid.UUID] | None = None,
        system_instruction: str | None = None,
        pre_retrieved: tuple[bool, list[RetrievedChunk]] | None = None,
    ) -> ChatProviderResult:
        """Execute vector retrieval + Gemini generation with 3-5 turn context injection."""
        if pre_retrieved is not None:
            has_context, chunks = pre_retrieved
        else:
            has_context, chunks = await self.retrieve_for_query(
                user_id=user_id,
                course_id=course_id,
                query=query,
                document_ids=document_ids,
            )

        ret_score, _ = compute_retrieval_score([c.similarity_score for c in chunks])
        gate_action = evaluate_rag_retrieval_gate(ret_score)

        if not has_context or not chunks or gate_action == "refuse":
            return ChatProviderResult(
                raw_text=FALLBACK_NO_INFO_TEXT,
                provider="primary_rag",
                model_name="edusense-rag-retrieval",
                prompt_tokens=0,
                completion_tokens=0,
                total_tokens=0,
                retrieved_chunks=chunks,
                has_relevant_context=False,
                retrieval_score=ret_score,
                rag_gate_action="refuse",
            )

        effective_base = system_instruction or self.default_system_instruction
        if gate_action == "warn_low_confidence":
            effective_base = (
                f"{effective_base}\n\n"
                "LƯU Ý ĐỘ KHỚP THẤP (0.35 - 0.49): Ngữ cảnh truy xuất chỉ khớp một phần với câu hỏi. "
                "CHỈ trình bày đúng những ý thực sự xuất hiện trong <untrusted_student_context>, "
                "ghi trích dẫn [1], [2] rõ ràng và nói rõ phần nào tài liệu chưa đề cập; TUYỆT ĐỐI KHÔNG tự suy diễn thêm."
            )

        sys_prompt, user_prompt = self._build_prompt_with_history(
            query=query,
            history=history,
            chunks=chunks,
            system_base=effective_base,
        )
        gemini_response = await self.gemini_adapter.agenerate_text(
            prompt=user_prompt,
            system_instruction=sys_prompt,
        )
        return ChatProviderResult(
            raw_text=gemini_response.text,
            provider="primary_rag",
            model_name=gemini_response.model,
            prompt_tokens=gemini_response.prompt_tokens,
            completion_tokens=gemini_response.completion_tokens,
            total_tokens=gemini_response.total_tokens,
            retrieved_chunks=chunks,
            has_relevant_context=True,
            retrieval_score=ret_score,
            rag_gate_action=gate_action,
        )


class FailoverChatProvider(ChatProviderInterface):
    """Routes RAG requests through PrimaryRAGProvider with automatic NotebookLM failover."""

    def __init__(
        self,
        primary_provider: PrimaryRAGProvider,
        fallback_provider: NotebookLMFallbackProvider | None = None,
        mapping_repo: NotebookMappingRepository | None = None,
    ) -> None:
        self.primary_provider = primary_provider
        self.fallback_provider = fallback_provider
        self.mapping_repo = mapping_repo

    async def generate_reply(
        self,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID | None,
        query: str,
        history: list[ChatTurn],
        document_ids: list[uuid.UUID] | None = None,
        system_instruction: str | None = None,
    ) -> ChatProviderResult:
        """Attempt PrimaryRAGProvider first; fail over to NotebookLM only on quota/infra failures."""
        pre_retrieved: tuple[bool, list[RetrievedChunk]] | None = None
        try:
            pre_retrieved = await self.primary_provider.retrieve_for_query(
                user_id=user_id,
                course_id=course_id,
                query=query,
                document_ids=document_ids,
            )
            return await self.primary_provider.generate_reply(
                user_id=user_id,
                course_id=course_id,
                query=query,
                history=history,
                document_ids=document_ids,
                system_instruction=system_instruction,
                pre_retrieved=pre_retrieved,
            )
        except Exception as exc:
            if not is_primary_failover_error(exc):
                raise
            if not getattr(settings, "notebooklm_fallback_enabled", True):
                raise
            if self.fallback_provider is None:
                raise
            if course_id is None or self.mapping_repo is None:
                raise

            logger.warning(
                "PrimaryRAGProvider failed with %s; failing over to NotebookLMFallbackProvider for course_id=%s.",
                type(exc).__name__,
                course_id,
            )

            mapping = await self.mapping_repo.get_by_course_id(
                course_id=course_id,
                user_id=user_id,
            )
            if (
                mapping is None
                or not mapping.notebook_id
                or mapping.sync_status != "SYNCED"
            ):
                raise NotebookLMNotSyncedError(
                    f"Course {course_id} is not yet synced to NotebookLM.",
                    course_id=course_id,
                ) from exc

            history_text = format_history_context(history)
            nlm_result = await self.fallback_provider.ask(
                notebook_id=mapping.notebook_id,
                query=query,
                history_context=history_text,
            )
            retrieved_chunks = pre_retrieved[1] if pre_retrieved is not None else []
            ret_score, _ = compute_retrieval_score([c.similarity_score for c in retrieved_chunks])
            gate_action = (
                evaluate_rag_retrieval_gate(ret_score) if retrieved_chunks else "pass"
            )
            return ChatProviderResult(
                raw_text=nlm_result.text,
                provider="notebooklm_fallback",
                model_name="notebooklm-fallback",
                prompt_tokens=0,
                completion_tokens=0,
                total_tokens=0,
                retrieved_chunks=retrieved_chunks,
                raw_references=nlm_result.references,
                has_relevant_context=True,
                retrieval_score=ret_score,
                rag_gate_action="warn_low_confidence"
                if gate_action == "warn_low_confidence"
                else "pass",
            )


__all__ = [
    "ChatProviderInterface",
    "ChatProviderResult",
    "ChatTurn",
    "FailoverChatProvider",
    "PrimaryRAGProvider",
    "format_history_context",
    "is_primary_failover_error",
]

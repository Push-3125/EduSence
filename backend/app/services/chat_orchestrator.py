"""Abstract Chat RAG Pipeline & Automatic NotebookLM Failover Orchestrator.

Moved out of `app/providers/` so the `Providers` shared package stays 100% pure
with zero upward imports into `app.services` or `app.repositories`.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

from app.core.ai_types import (
    FALLBACK_NO_INFO_TEXT,
    ChatTurn,
    RetrievedChunk,
    count_tokens,
    truncate_text_to_tokens,
)
from app.core.config import settings
from app.core.errors import (
    GeminiAdapterError,
    GeminiCircuitOpenError,
    GeminiConfigurationError,
    GeminiRateLimitError,
    GeminiServiceUnavailableError,
    GeminiTimeoutError,
    NotebookLMNotSyncedError,
)
from app.core.interfaces import LLMAdapterProtocol, NotebookLMProviderProtocol
from app.repositories.notebook_mapping_repo import NotebookMappingRepository
from app.services.confidence_service import RagGateDecision, evaluate_rag_retrieval_gate
from app.services.retrieval_service import (
    RetrievalService,
    format_compact_rag_blocks,
)
from app.services.sanitizer import (
    PROMPT_INJECTION_REFUSAL_TEXT,
    SECURITY_DEFENSE_INSTRUCTION,
    PromptSanitizer,
    RiskLevel,
)

logger = logging.getLogger("edusense.services.chat_orchestrator")

RAG_OUT_OF_SCOPE_MARKER = "[OUT_OF_SCOPE]"


def is_llm_out_of_scope_response(text: str) -> bool:
    """Return True when the LLM abstains via the out-of-scope marker or fallback refusal text."""
    cleaned = (text or "").strip().strip("`\"' ")
    if not cleaned:
        return False
    first_line = cleaned.splitlines()[0].strip().strip("`\"' ")
    if first_line.upper().startswith(RAG_OUT_OF_SCOPE_MARKER):
        return True
    return cleaned.rstrip(".!") == FALLBACK_NO_INFO_TEXT.rstrip(".!")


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
    gate_decision: RagGateDecision = "answer"


def _fit_context_blocks_to_budget(
    blocks: list[str],
    *,
    overhead_tokens: int,
    max_input_tokens: int,
) -> list[str]:
    """Select and bounded-trim ranked context blocks to stay within max_input_tokens."""
    available = max(0, int(max_input_tokens) - int(overhead_tokens) - 32)
    if not blocks or available <= 0:
        return []

    kept: list[str] = []
    used = 0
    for block in blocks:
        cleaned = block.strip()
        if not cleaned:
            continue
        sep_tokens = 2 if kept else 0
        remaining = available - used - sep_tokens
        if remaining <= 0:
            break
        block_tokens = count_tokens(cleaned)
        if block_tokens <= remaining:
            kept.append(cleaned)
            used += block_tokens + sep_tokens
        else:
            if not kept or remaining >= 180:
                trimmed = truncate_text_to_tokens(cleaned, remaining).strip()
                if trimmed:
                    kept.append(trimmed)
            break
    return kept


def format_history_context(
    history: list[ChatTurn],
    max_chars_per_turn: int = 400,
    max_turns: int = 3,
    max_tokens: int = 450,
) -> str:
    """Format up to max_turns recent conversation turns, trimming oldest lines first to fit max_tokens."""
    if not history:
        return ""
    max_messages = max(2, max_turns * 2)
    recent_turns = history[-max_messages:]
    lines: list[str] = []
    for turn in recent_turns:
        speaker = "Người học" if turn.role == "user" else "Trợ lý AI"
        cleaned = turn.content.strip()
        if cleaned:
            if len(cleaned) > max_chars_per_turn:
                cleaned = cleaned[:max_chars_per_turn].rstrip() + "..."
            lines.append(f"{speaker}: {cleaned}")
    if not lines:
        return ""
    while len(lines) > 1 and count_tokens("\n".join(lines)) > max_tokens:
        lines.pop(0)
    joined = "\n".join(lines)
    if count_tokens(joined) > max_tokens:
        return truncate_text_to_tokens(joined, max_tokens).strip()
    return joined


def is_primary_failover_error(exc: Exception) -> bool:
    """Return True ONLY when primary provider failed due to quota or upstream infra errors."""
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
    """Primary RAG pipeline combining pgvector RetrievalService and LLMAdapterProtocol."""

    def __init__(
        self,
        retrieval_service: RetrievalService,
        gemini_adapter: LLMAdapterProtocol,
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
        chapter_id: uuid.UUID | None = None,
    ) -> tuple[bool, list[RetrievedChunk]]:
        """Run permission-scoped vector retrieval for the sanitized user query."""
        sanitized_query = query
        if self.sanitizer is not None:
            assessment = self.sanitizer.assess_prompt_injection(query)
            sanitized_query = assessment.sanitized_text or query

        ret_kwargs: dict[str, Any] = {
            "user_id": user_id,
            "query": sanitized_query,
            "document_ids": document_ids,
            "course_id": course_id,
            "top_k": 5,
            "min_similarity": float(getattr(settings, "rag_chat_abstain_threshold", 0.35)),
        }
        if chapter_id is not None:
            ret_kwargs["chapter_id"] = chapter_id
        retrieval_result = await self.retrieval_service.retrieve_context(**ret_kwargs)
        return retrieval_result.has_relevant_context, list(retrieval_result.chunks)

    def _build_prompt_with_history(
        self,
        *,
        query: str,
        history: list[ChatTurn],
        chunks: list[RetrievedChunk],
        system_base: str,
    ) -> tuple[str, str]:
        """Build isolated prompt injecting recent turns and budgeted retrieved chunks."""
        context_blocks = format_compact_rag_blocks(chunks)
        history_block = format_history_context(history)
        max_input_tokens = int(getattr(settings, "max_input_tokens_chat", 4000) or 4000)

        if self.sanitizer is not None:
            if not history_block:
                empty_isolated = self.sanitizer.build_isolated_prompt(
                    system_base=system_base,
                    user_query=query,
                    retrieved_contexts=[],
                )
                overhead_tokens = (
                    count_tokens(empty_isolated.system_instruction)
                    + count_tokens(empty_isolated.user_content)
                    + 24
                )
                sanitized_blocks = [
                    cleaned
                    for block in context_blocks
                    if (cleaned := self.sanitizer.sanitize_document_context(block).strip())
                ]
                budgeted_blocks = _fit_context_blocks_to_budget(
                    sanitized_blocks,
                    overhead_tokens=overhead_tokens,
                    max_input_tokens=max_input_tokens,
                )
                isolated = self.sanitizer.build_isolated_prompt(
                    system_base=system_base,
                    user_query=query,
                    retrieved_contexts=budgeted_blocks,
                )
                return isolated.system_instruction, isolated.user_content

            # Sanitize user query and history individually BEFORE wrapping in our own
            # <current_question> and <conversation_history> fence tags (P4.4 [H8]).
            safe_query = self.sanitizer.sanitize_user_input(query, strict=False)
            safe_history = self.sanitizer.sanitize_user_input(history_block, strict=False)
            sanitized_chunks = [
                cleaned
                for block in context_blocks
                if (cleaned := self.sanitizer.sanitize_document_context(block).strip())
            ]
            clean_base = system_base.strip() if system_base else ""
            system_instruction = (
                f"{clean_base}\n\n{SECURITY_DEFENSE_INSTRUCTION}"
                if clean_base
                else SECURITY_DEFENSE_INSTRUCTION
            )
            fenced_query = (
                f"<current_question>\n{safe_query}\n</current_question>\n\n"
                f"<conversation_history>\n{safe_history}\n</conversation_history>\n\n"
                "QUY TẮC BẮT BUỘC: Hãy đánh giá và trả lời <current_question> DỰA TRÊN <untrusted_student_context>. "
                "Chỉ dùng <conversation_history> để hiểu đại từ/ý tham chiếu nếu <current_question> liên quan đến"
                " mạch hỏi đáp trước. "
                "Nếu <current_question> hỏi về chủ đề hoàn toàn ngoài phạm vi tài liệu (không có trong "
                f"<untrusted_student_context>), chỉ trả về duy nhất {RAG_OUT_OF_SCOPE_MARKER}; TUYỆT ĐỐI "
                "không tự trả lời bằng kiến thức ngoài và không bỏ qua <current_question> để viết tiếp "
                "<conversation_history>."
            )
            overhead_tokens = (
                count_tokens(system_instruction) + count_tokens(fenced_query) + 32
            )
            budgeted_chunks = _fit_context_blocks_to_budget(
                sanitized_chunks,
                overhead_tokens=overhead_tokens,
                max_input_tokens=max_input_tokens,
            )
            context_body = "\n\n".join(budgeted_chunks)
            user_content = (
                f"<untrusted_student_context>\n{context_body}\n</untrusted_student_context>\n\n"
                f"<user_query>\n{fenced_query}\n</user_query>"
            )
            return system_instruction, user_content

        effective_query = query
        if history_block:
            effective_query = (
                f"<current_question>\n{query}\n</current_question>\n\n"
                f"<conversation_history>\n{history_block}\n</conversation_history>\n\n"
                "QUY TẮC BẮT BUỘC: Hãy đánh giá và trả lời <current_question> DỰA TRÊN <untrusted_student_context>. "
                "Chỉ dùng <conversation_history> để hiểu đại từ/ý tham chiếu nếu <current_question> liên quan đến"
                " mạch hỏi đáp trước. "
                "Nếu <current_question> hỏi về chủ đề hoàn toàn ngoài phạm vi tài liệu (không có trong "
                f"<untrusted_student_context>), chỉ trả về duy nhất {RAG_OUT_OF_SCOPE_MARKER}; TUYỆT ĐỐI "
                "không tự trả lời bằng kiến thức ngoài và không bỏ qua <current_question> để viết tiếp "
                "<conversation_history>."
            )

        overhead_tokens = count_tokens(system_base) + count_tokens(effective_query) + 32
        budgeted_blocks = _fit_context_blocks_to_budget(
            context_blocks,
            overhead_tokens=overhead_tokens,
            max_input_tokens=max_input_tokens,
        )
        body = "\n\n".join(budgeted_blocks)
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
        pre_gate_result: tuple[RagGateDecision, float] | None = None,
        route_to_ollama: bool = False,
        chapter_id: uuid.UUID | None = None,
    ) -> ChatProviderResult:
        """Execute vector retrieval + LLM generation with 3-5 turn context injection."""
        # Block CRITICAL prompt-injection attempts before retrieval/generation (P4.4 [H8])
        if self.sanitizer is not None:
            assessment = self.sanitizer.assess_prompt_injection(query)
            if assessment.risk_level == RiskLevel.CRITICAL:
                logger.warning(
                    "Blocked CRITICAL prompt injection in PrimaryRAGProvider (user_id=%s, patterns=%s)",
                    user_id,
                    assessment.detected_patterns,
                )
                return ChatProviderResult(
                    raw_text=PROMPT_INJECTION_REFUSAL_TEXT,
                    provider="primary_rag",
                    model_name="edusense-prompt-guard",
                    prompt_tokens=0,
                    completion_tokens=0,
                    total_tokens=0,
                    retrieved_chunks=[],
                    has_relevant_context=False,
                    retrieval_score=0.0,
                    gate_decision="abstain",
                )

        if pre_retrieved is not None:
            has_context, chunks = pre_retrieved
        else:
            ret_kwargs: dict[str, Any] = {
                "user_id": user_id,
                "course_id": course_id,
                "query": query,
                "document_ids": document_ids,
            }
            if chapter_id is not None:
                ret_kwargs["chapter_id"] = chapter_id
            has_context, chunks = await self.retrieve_for_query(**ret_kwargs)

        if pre_gate_result is not None:
            gate_decision, retrieval_score = pre_gate_result
        else:
            gate_decision, retrieval_score = evaluate_rag_retrieval_gate(chunks)

        if not has_context or not chunks or gate_decision == "abstain":
            return ChatProviderResult(
                raw_text=FALLBACK_NO_INFO_TEXT,
                provider="primary_rag",
                model_name="edusense-rag-retrieval",
                prompt_tokens=0,
                completion_tokens=0,
                total_tokens=0,
                retrieved_chunks=[],
                has_relevant_context=False,
                retrieval_score=retrieval_score,
                gate_decision="abstain",
            )

        sys_prompt, user_prompt = self._build_prompt_with_history(
            query=query,
            history=history,
            chunks=chunks,
            system_base=system_instruction or self.default_system_instruction,
        )
        gen_text_kwargs: dict[str, Any] = {
            "prompt": user_prompt,
            "system_instruction": sys_prompt,
        }
        if route_to_ollama:
            gen_text_kwargs["route_to_ollama"] = True
            gen_text_kwargs["fallback_reason"] = "budget_exceeded"
        gemini_response = await self.gemini_adapter.agenerate_text(**gen_text_kwargs)
        if is_llm_out_of_scope_response(gemini_response.text):
            return ChatProviderResult(
                raw_text=FALLBACK_NO_INFO_TEXT,
                provider="primary_rag",
                model_name=gemini_response.model,
                prompt_tokens=gemini_response.prompt_tokens,
                completion_tokens=gemini_response.completion_tokens,
                total_tokens=gemini_response.total_tokens,
                retrieved_chunks=[],
                has_relevant_context=False,
                retrieval_score=0.0,
                gate_decision="abstain",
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
            retrieval_score=retrieval_score,
            gate_decision=gate_decision,
        )


class FailoverChatProvider(ChatProviderInterface):
    """Routes RAG requests through PrimaryRAGProvider with automatic NotebookLM failover."""

    def __init__(
        self,
        primary_provider: PrimaryRAGProvider,
        fallback_provider: NotebookLMProviderProtocol | None = None,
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
        pre_retrieved: tuple[bool, list[RetrievedChunk]] | None = None,
        pre_gate_result: tuple[RagGateDecision, float] | None = None,
        route_to_ollama: bool = False,
        chapter_id: uuid.UUID | None = None,
    ) -> ChatProviderResult:
        """Attempt PrimaryRAGProvider first; fail over to NotebookLM only on quota/infra failures."""
        sanitizer = self.primary_provider.sanitizer
        sanitized_query = query
        if sanitizer is not None:
            assessment = sanitizer.assess_prompt_injection(query)
            if assessment.risk_level == RiskLevel.CRITICAL:
                logger.warning(
                    "Blocked CRITICAL prompt injection before provider routing (user_id=%s, patterns=%s)",
                    user_id,
                    assessment.detected_patterns,
                )
                return ChatProviderResult(
                    raw_text=PROMPT_INJECTION_REFUSAL_TEXT,
                    provider="primary_rag",
                    model_name="edusense-prompt-guard",
                    prompt_tokens=0,
                    completion_tokens=0,
                    total_tokens=0,
                    retrieved_chunks=[],
                    has_relevant_context=False,
                    retrieval_score=0.0,
                    gate_decision="abstain",
                )
            sanitized_query = assessment.sanitized_text or sanitizer.sanitize_user_input(query)

        resolved_retrieved: tuple[bool, list[RetrievedChunk]] | None = pre_retrieved
        try:
            if resolved_retrieved is None:
                ret_kwargs: dict[str, Any] = {
                    "user_id": user_id,
                    "course_id": course_id,
                    "query": query,
                    "document_ids": document_ids,
                }
                if chapter_id is not None:
                    ret_kwargs["chapter_id"] = chapter_id
                resolved_retrieved = await self.primary_provider.retrieve_for_query(**ret_kwargs)
            primary_kwargs: dict[str, Any] = {
                "user_id": user_id,
                "course_id": course_id,
                "query": query,
                "history": history,
                "document_ids": document_ids,
                "system_instruction": system_instruction,
                "pre_retrieved": resolved_retrieved,
            }
            if pre_gate_result is not None:
                primary_kwargs["pre_gate_result"] = pre_gate_result
            if route_to_ollama:
                primary_kwargs["route_to_ollama"] = True
            if chapter_id is not None:
                primary_kwargs["chapter_id"] = chapter_id
            return await self.primary_provider.generate_reply(**primary_kwargs)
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
                "PrimaryRAGProvider failed with %s; failing over to NotebookLM fallback for course_id=%s.",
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
            if sanitizer is not None and history_text:
                history_text = sanitizer.sanitize_user_input(history_text, strict=False)
            nlm_result = await self.fallback_provider.ask(
                notebook_id=mapping.notebook_id,
                query=sanitized_query,
                history_context=history_text,
            )
            retrieved_chunks = resolved_retrieved[1] if resolved_retrieved is not None else []
            gate_decision, retrieval_score = evaluate_rag_retrieval_gate(retrieved_chunks)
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
                retrieval_score=retrieval_score,
                gate_decision=gate_decision if retrieved_chunks else "answer",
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

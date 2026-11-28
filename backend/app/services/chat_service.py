"""AI Chat Service handling multi-turn conversations, quota reservation, and telemetry (US 2.12 / US 2.13).

Adheres strictly to:
- Invariant 2 (Layering): Routers -> Services -> Repositories.
- Invariant 4: Call Gemini ONLY through GeminiAdapter in app/providers/gemini_adapter.py.
- Invariant 6: Strict Tenant Isolation. All operations scoped to user_id.
- Invariant 7: Atomic quota reservation before LLM call via quota_service.reserve.
  If quota is exhausted -> QuotaExceededError (429).
  If Redis is down -> QuotaServiceUnavailableError (503 fail-closed).
- Telemetry: Log token metrics and cost via usage_logger.log_ai_call without storing prompts.
- US 2.13: Responses labeled "AI-Generated" with disclaimer.
"""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import Depends

from app.core.config import settings
from app.core.errors import GlobalChatExceptionHandler
from app.core.prompts import (
    AI_OUTPUT_FORMAT_INSTRUCTIONS,
    EDUSENSE_AUDIENCE_AND_TONE_INSTRUCTION,
)
from app.providers.ai_gateway import ai_routing_scope
from app.providers.chat_provider import (
    ChatProviderInterface,
    ChatTurn,
    FailoverChatProvider,
    PrimaryRAGProvider,
)
from app.providers.gemini_adapter import (
    AllAIProvidersUnavailableError,
    ChatMessage,
    GeminiAdapter,
    get_gemini_adapter,
)
from app.providers.notebooklm_provider import (
    NotebookLMError,
    NotebookLMFallbackProvider,
    get_notebooklm_provider,
)
from app.providers.response_normalizer import NormalizedCitation, ResponseNormalizer
from app.providers.usage_logger import (
    AIUsageLogger,
    get_ai_usage_logger,
    sanitize_error_message,
)
from app.repositories.audit_repo import AuditRepository, get_audit_repo
from app.repositories.chat_repo import (
    AIConversation,
    AIMessage,
    ChatRepository,
    get_chat_repo,
)
from app.repositories.course_repo import CourseRepository, get_course_repo
from app.repositories.notebook_mapping_repo import (
    NotebookMappingRepository,
    get_notebook_mapping_repo,
)
from app.repositories.notification_repo import NotificationRepository, get_notification_repo
from app.repositories.user_repo import UserRepository, get_user_repo
from app.services.email_service import EmailService, get_email_service
from app.services.grounding_checker import (
    GroundingChecker,
    get_grounding_checker,
)
from app.services.quota_service import (
    AIQuotaService,
    QuotaExceededError,
    QuotaServiceUnavailableError,
    get_quota_service,
)
from app.services.retrieval_service import (
    RetrievalService,
    RetrievedChunk,
    get_retrieval_service,
)
from app.services.sanitizer import (
    PromptSanitizer,
    get_prompt_sanitizer,
)
from app.services.token_budget_service import (
    TokenBudgetExceededError,
    TokenBudgetService,
    TokenBudgetUnavailableError,
    count_tokens,
    get_token_budget_service,
)
from app.worker.tasks.notebook_tasks import enqueue_notebooklm_sync

logger = logging.getLogger("edusense.services.chat")

# In-process daily deduplication guard for admin alert emails when no admin DB row exists
_SENT_DAILY_EMAIL_ALERTS: set[str] = set()

# ---------------------------------------------------------------------------
# Domain Exceptions
# ---------------------------------------------------------------------------


class ChatServiceError(Exception):
    """Base exception for all chat service domain errors."""


class ConversationNotFoundError(ChatServiceError):
    """Raised when conversation does not exist or does not belong to the user."""


class InvalidMessageError(ChatServiceError):
    """Raised when message content or input is invalid."""


class CourseAccessDeniedError(ChatServiceError):
    """Raised when a user references a course they do not own or are not enrolled in."""


# ---------------------------------------------------------------------------
# Domain Data Transfer Objects (DTOs)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CitationDTO:
    """Decoupled DTO representing a verified source citation on an assistant reply."""

    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    page_number: int | None = None
    excerpt: str | None = None
    relevance_score: float = 0.0
    citation_order: int = 1


@dataclass
class MessageDTO:
    """Decoupled DTO representing an AI chat message."""

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    model_name: str | None
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int | None
    created_at: datetime
    citations: list[CitationDTO] = field(default_factory=list)
    provider: str | None = None
    confidence_score: float | None = None
    confidence_level: str | None = None
    confidence_breakdown: dict[str, Any] | None = None
    gate_decision: str | None = None


@dataclass
class ConversationDTO:
    """Decoupled DTO representing an AI conversation header and summary."""

    id: uuid.UUID
    user_id: uuid.UUID
    title: str | None
    course_id: uuid.UUID | None
    conversation_type: str
    created_at: datetime
    updated_at: datetime
    message_count: int = 0
    last_message_preview: str | None = None


@dataclass
class ChatResponseDTO:
    """Standardized DTO for AI-generated assistant replies."""

    message: MessageDTO
    is_ai_generated: bool = True
    disclaimer: str = (
        "AI-Generated response. Please verify critical academic information."
    )
    provider: str | None = None
    citations: list[CitationDTO] = field(default_factory=list)
    degraded: bool = False
    reason: str | None = None
    degraded_message: str | None = None
    confidence_score: float | None = None
    confidence_level: str | None = None
    confidence_breakdown: dict[str, Any] | None = None
    gate_decision: str | None = None


# ---------------------------------------------------------------------------
# Mappers
# ---------------------------------------------------------------------------


def _to_citation_dto(citation: NormalizedCitation) -> CitationDTO:
    """Map NormalizedCitation to service-layer CitationDTO."""
    return CitationDTO(
        chunk_id=citation.chunk_id,
        document_id=citation.document_id,
        document_title=citation.document_title,
        page_number=citation.page_number,
        excerpt=citation.excerpt,
        relevance_score=citation.relevance_score,
        citation_order=citation.citation_order,
    )


def _to_message_dto(
    msg: AIMessage,
    *,
    citations: list[CitationDTO] | None = None,
    provider: str | None = None,
) -> MessageDTO:
    """Map AIMessage ORM model to MessageDTO."""
    return MessageDTO(
        id=msg.id,
        conversation_id=msg.conversation_id,
        role=msg.role,
        content=msg.content,
        model_name=msg.model_name,
        prompt_tokens=msg.prompt_tokens,
        completion_tokens=msg.completion_tokens,
        latency_ms=msg.latency_ms,
        created_at=msg.created_at,
        citations=citations if citations is not None else [],
        provider=provider,
        confidence_score=getattr(msg, "confidence_score", None),
        confidence_level=getattr(msg, "confidence_level", None),
        confidence_breakdown=getattr(msg, "confidence_breakdown", None),
        gate_decision=getattr(msg, "gate_decision", None),
    )


def _to_conversation_dto(conv: AIConversation) -> ConversationDTO:
    """Map AIConversation ORM model to ConversationDTO with message metrics."""
    # Use __dict__ to avoid triggering async lazy load on unloaded relationships
    messages = conv.__dict__.get("messages") or []
    message_count = len(messages)
    last_preview = None
    if messages:
        last_msg = messages[-1]
        last_preview = (
            last_msg.content[:100] + "..." if len(last_msg.content) > 100 else last_msg.content
        )

    return ConversationDTO(
        id=conv.id,
        user_id=conv.user_id,
        title=conv.title,
        course_id=conv.course_id,
        conversation_type=conv.conversation_type,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        message_count=message_count,
        last_message_preview=last_preview,
    )


# ---------------------------------------------------------------------------
# Chat Service Implementation
# ---------------------------------------------------------------------------


class ChatService:
    """Orchestrates AI chatbot conversation workflows, quota management, and telemetry."""

    DEFAULT_SYSTEM_INSTRUCTION = (
        "You are EduSense AI, an intelligent, helpful, and supportive learning assistant "
        "for all learners (students, pupils, working professionals, and self-learners). "
        "Provide clear, accurate, and structured educational explanations. "
        "Help learners understand concepts, structure their thoughts, solve problems, and study effectively.\n\n"
        f"{EDUSENSE_AUDIENCE_AND_TONE_INSTRUCTION}\n\n"
        f"{AI_OUTPUT_FORMAT_INSTRUCTIONS}"
    )

    def __init__(
        self,
        chat_repo: ChatRepository,
        gemini_adapter: GeminiAdapter,
        quota_service: AIQuotaService,
        usage_logger: AIUsageLogger,
        retrieval_service: RetrievalService | None = None,
        sanitizer: PromptSanitizer | None = None,
        grounding_checker: GroundingChecker | None = None,
        course_repo: CourseRepository | None = None,
        notebook_mapping_repo: NotebookMappingRepository | None = None,
        notebooklm_provider: NotebookLMFallbackProvider | None = None,
        chat_provider: ChatProviderInterface | None = None,
        response_normalizer: ResponseNormalizer | None = None,
        audit_repo: AuditRepository | None = None,
        notification_repo: NotificationRepository | None = None,
        user_repo: UserRepository | None = None,
        email_service: EmailService | None = None,
        sync_dispatcher: Callable[..., bool] | None = None,
        token_budget_service: TokenBudgetService | None = None,
    ) -> None:
        self.chat_repo = chat_repo
        self.gemini_adapter = gemini_adapter
        self.quota_service = quota_service
        self.usage_logger = usage_logger
        self.retrieval_service = retrieval_service
        self.sanitizer = sanitizer
        self.grounding_checker = grounding_checker
        self.course_repo = course_repo
        self.notebook_mapping_repo = notebook_mapping_repo
        self.notebooklm_provider = notebooklm_provider
        self.chat_provider = chat_provider
        self.response_normalizer = response_normalizer or ResponseNormalizer(
            grounding_checker=grounding_checker
        )
        self.audit_repo = audit_repo
        self.notification_repo = notification_repo
        self.user_repo = user_repo
        self.email_service = email_service
        self.sync_dispatcher = sync_dispatcher or enqueue_notebooklm_sync
        self.token_budget_service = token_budget_service

    async def _resolve_token_budget_routing(
        self,
        *,
        user_id: uuid.UUID,
        estimated_tokens: int,
        plan_code: str,
    ) -> tuple[bool, Literal["none", "cloud_outage", "budget_exceeded"]]:
        """Check YC 3 daily token budget; return (route_to_ollama, fallback_reason)."""
        if self.token_budget_service is None or getattr(self.token_budget_service, "_redis", None) is None:
            return False, "none"
        try:
            decision = await self.token_budget_service.check_and_reserve_daily_tokens(
                user_id=user_id,
                estimated_tokens=max(1, estimated_tokens),
                plan_code=plan_code,
            )
            if decision.route_to_ollama:
                return True, "budget_exceeded"
            return False, "none"
        except TokenBudgetUnavailableError:
            return False, "none"

    @staticmethod
    def _build_rag_degraded_excerpts(
        chunks: list[RetrievedChunk],
        fallback_reason: str,
    ) -> tuple[str, list[CitationDTO], str]:
        """Build Tier 4 Graceful Degradation reply showing direct Vector DB document excerpts."""
        if fallback_reason == "budget_exceeded":
            notice = (
                "Bạn đã chạm giới hạn ngân sách token AI trong ngày và hệ thống Local AI dự phòng "
                "đang tạm không khả dụng. Dưới đây là các đoạn trích tài liệu gốc liên quan nhất "
                "từ học liệu của bạn để bạn tham khảo trực tiếp:"
            )
        else:
            notice = (
                "Hệ thống AI hiện đang tạm gián đoạn. Dưới đây là các đoạn trích tài liệu gốc "
                "liên quan nhất từ kho học liệu môn học của bạn để bạn đối chiếu trực tiếp:"
            )

        if not chunks:
            fallback_text = (
                f"{notice}\n\n"
                "Hiện chưa tìm thấy đoạn trích tài liệu trực tiếp cho câu hỏi này. "
                "Bạn có thể thử lại sau ít phút hoặc xem lại mục Tóm tắt chương."
            )
            return fallback_text, [], notice

        lines = [notice, ""]
        citations: list[CitationDTO] = []
        for idx, ch in enumerate(chunks[:4], start=1):
            page_label = f" (Trang {ch.page_number})" if ch.page_number else ""
            excerpt = (ch.content or "").strip()
            short_excerpt = excerpt[:450].rstrip() + ("..." if len(excerpt) > 450 else "")
            lines.append(f"**[{idx}] {ch.document_title}{page_label}**")
            lines.append(f"> {short_excerpt}")
            lines.append("")
            citations.append(
                CitationDTO(
                    chunk_id=ch.chunk_id,
                    document_id=ch.document_id,
                    document_title=ch.document_title,
                    page_number=ch.page_number,
                    excerpt=short_excerpt,
                    relevance_score=round(float(ch.similarity_score or 0.0), 4),
                    citation_order=idx,
                )
            )
        return "\n".join(lines).strip(), citations, notice

    async def _verify_course_access(
        self,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID | None,
    ) -> None:
        """Verify course ownership/access before touching any AI provider (Task 4.3)."""
        if course_id is None or self.course_repo is None:
            return
        course = await self.course_repo.get_by_id_and_user(
            course_id=course_id,
            user_id=user_id,
        )
        if course is None:
            raise CourseAccessDeniedError("Course not found or access denied.")

    async def create_conversation(
        self,
        user_id: uuid.UUID,
        title: str | None = None,
        course_id: uuid.UUID | None = None,
        conversation_type: str = "general",
    ) -> ConversationDTO:
        """Create a new chat conversation for a student."""
        await self._verify_course_access(user_id=user_id, course_id=course_id)
        if hasattr(self.chat_repo, "delete_empty_conversations"):
            await self.chat_repo.delete_empty_conversations(
                user_id=user_id, min_age_seconds=0
            )
        clean_title = title.strip() if title else None
        conv = await self.chat_repo.create_conversation(
            user_id=user_id,
            title=clean_title,
            course_id=course_id,
            conversation_type=conversation_type,
        )
        return _to_conversation_dto(conv)

    async def get_conversation(
        self,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
    ) -> tuple[ConversationDTO, list[MessageDTO]]:
        """Retrieve conversation and its messages enforcing tenant ownership.

        Args:
            user_id: Authenticated student UUID.
            conversation_id: Conversation UUID.

        Returns:
            Tuple of (ConversationDTO, list of MessageDTO).

        Raises:
            ConversationNotFoundError: If conversation is not found or unauthorized.
        """
        conv = await self.chat_repo.get_conversation(
            user_id=user_id,
            conversation_id=conversation_id,
        )
        if conv is None:
            raise ConversationNotFoundError("Conversation not found.")

        if (
            type(self.chat_repo) is ChatRepository
            and hasattr(self.chat_repo, "session")
            and "messages" in conv.__dict__
        ):
            messages = list(conv.messages)[:100]
        else:
            messages = await self.chat_repo.get_messages(
                user_id=user_id,
                conversation_id=conversation_id,
            )

        citations_by_msg: dict[uuid.UUID, list[CitationDTO]] = {}
        assistant_msg_ids = [m.id for m in messages if m.role == "assistant"]
        if (
            assistant_msg_ids
            and self.grounding_checker is not None
            and self.grounding_checker.citation_repo is not None
            and hasattr(self.grounding_checker.citation_repo, "get_citations_by_message_ids")
        ):
            try:
                raw_citations_map = (
                    await self.grounding_checker.citation_repo.get_citations_by_message_ids(
                        assistant_msg_ids
                    )
                )
                for msg_id, cit_rows in raw_citations_map.items():
                    dtos: list[CitationDTO] = []
                    for c in cit_rows:
                        chunk = getattr(c, "chunk", None)
                        doc = getattr(chunk, "document", None) if chunk is not None else None
                        if chunk is None:
                            continue
                        doc_title = (
                            getattr(doc, "title", None) if doc is not None else None
                        ) or "Tài liệu học tập"
                        excerpt = c.quoted_text or (
                            chunk.content[:200] if getattr(chunk, "content", None) else None
                        )
                        dtos.append(
                            CitationDTO(
                                chunk_id=c.chunk_id,
                                document_id=chunk.document_id,
                                document_title=doc_title,
                                page_number=getattr(chunk, "page_number", None),
                                excerpt=excerpt,
                                relevance_score=float(c.relevance_score or 0.0),
                                citation_order=int(c.citation_order or 1),
                            )
                        )
                    citations_by_msg[msg_id] = dtos
            except Exception as cit_exc:
                logger.warning(
                    "Failed to hydrate citations for conversation %s: %s",
                    conversation_id,
                    sanitize_error_message(str(cit_exc)),
                )

        msg_dtos: list[MessageDTO] = []
        for m in messages:
            inferred_provider: str | None = None
            if m.role == "assistant" and m.model_name != "edusense-degraded":
                if m.model_name == "notebooklm-fallback":
                    inferred_provider = "notebooklm_fallback"
                elif conv.conversation_type == "rag":
                    inferred_provider = "primary_rag"
            msg_dtos.append(
                _to_message_dto(
                    m,
                    citations=citations_by_msg.get(m.id, []),
                    provider=inferred_provider,
                )
            )
        return _to_conversation_dto(conv), msg_dtos

    async def list_conversations(
        self,
        user_id: uuid.UUID,
        skip: int = 0,
        limit: int = 50,
        course_id: uuid.UUID | None = None,
    ) -> tuple[list[ConversationDTO], int]:
        """List paginated conversations for the authenticated user.

        Args:
            user_id: Authenticated student UUID.
            skip: Number of records to skip.
            limit: Maximum records to return.
            course_id: Optional course filter.

        Returns:
            Tuple of (list of ConversationDTO, total_count).
        """
        if hasattr(self.chat_repo, "delete_empty_conversations"):
            await self.chat_repo.delete_empty_conversations(
                user_id=user_id, min_age_seconds=30
            )
        convs, total = await self.chat_repo.list_conversations(
            user_id=user_id,
            skip=skip,
            limit=limit,
            course_id=course_id,
        )
        return [_to_conversation_dto(c) for c in convs], total

    async def update_title(
        self,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
        title: str,
    ) -> ConversationDTO:
        """Update conversation title enforcing ownership and validation.

        Args:
            user_id: Authenticated student UUID.
            conversation_id: Conversation UUID.
            title: New conversation title.

        Returns:
            Updated ConversationDTO.

        Raises:
            InvalidMessageError: If title is empty or too long.
            ConversationNotFoundError: If conversation does not exist or unauthorized.
        """
        clean_title = title.strip() if title else ""
        if not clean_title:
            raise InvalidMessageError("Conversation title cannot be empty or whitespace.")
        if len(clean_title) > 255:
            raise InvalidMessageError("Conversation title cannot exceed 255 characters.")

        conv = await self.chat_repo.update_conversation_title(
            user_id=user_id,
            conversation_id=conversation_id,
            title=clean_title,
        )
        if conv is None:
            raise ConversationNotFoundError("Conversation not found.")

        return _to_conversation_dto(conv)

    async def delete_conversation(
        self,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
    ) -> None:
        """Permanently delete a conversation enforcing tenant isolation.

        Args:
            user_id: Authenticated student UUID.
            conversation_id: Conversation UUID.

        Raises:
            ConversationNotFoundError: If conversation not found or unauthorized.
        """
        deleted = await self.chat_repo.delete_conversation(
            user_id=user_id,
            conversation_id=conversation_id,
        )
        if not deleted:
            raise ConversationNotFoundError("Conversation not found.")

    async def send_message(
        self,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
        content: str,
        plan_code: str = "free",
        document_ids: list[uuid.UUID] | None = None,
        chapter_id: uuid.UUID | None = None,
    ) -> ChatResponseDTO:
        """Send a message to an AI conversation, execute multi-turn LLM generation, and track quota.

        Workflow:
        1. Validates conversation exists and belongs to user_id.
        2. Validates content is non-empty.
        3. Wraps with quota_service.reserve(user_id, plan_code):
           - If quota exceeded -> raises QuotaExceededError.
           - If Redis down -> raises QuotaServiceUnavailableError.
        4. Saves student user message in DB (role="user").
        5. If conversation_type == "rag" and retrieval_service is available:
           - Executes RAG workflow with vector retrieval, GroundingChecker, citations, and telemetry.
        6. Otherwise executes general multi-turn chat workflow.
        7. Returns ChatResponseDTO.

        Args:
            user_id: Authenticated student UUID.
            conversation_id: Conversation UUID.
            content: User message prompt content.
            plan_code: Subscription tier ('free' or 'pro').
            document_ids: Optional document UUIDs to scope retrieval in RAG mode.

        Returns:
            ChatResponseDTO containing generated assistant message and AI disclosure.

        Raises:
            ConversationNotFoundError: If conversation does not exist or unauthorized.
            InvalidMessageError: If message content is empty or whitespace.
            QuotaExceededError: If daily AI generation quota is reached.
            QuotaServiceUnavailableError: If Redis quota counter is unavailable.
        """
        # 1. Validates conversation exists and belongs to user_id
        conv = await self.chat_repo.get_conversation(
            user_id=user_id,
            conversation_id=conversation_id,
        )
        if conv is None:
            raise ConversationNotFoundError("Conversation not found.")

        # 2. Validates content is non-empty
        clean_content = content.strip() if content else ""
        if not clean_content:
            raise InvalidMessageError("Message content cannot be empty or whitespace.")

        # If conversation is RAG mode and retrieval_service is configured, route to RAG workflow
        if conv.conversation_type == "rag" and self.retrieval_service is not None:
            return await self._send_rag_message(
                user_id=user_id,
                conv=conv,
                clean_content=clean_content,
                plan_code=plan_code,
                document_ids=document_ids,
                chapter_id=chapter_id,
            )

        # 3. Wraps with atomic quota reservation (auto refunds on failure)
        try:
            async with self.quota_service.reserve(user_id=user_id, plan_code=plan_code):
                # 4. Saves student user message in DB (role="user")
                await self.chat_repo.add_message(
                    conversation_id=conversation_id,
                    role="user",
                    content=clean_content,
                )

                # 5. Retrieves recent messages history (format as ChatMessage for GeminiAdapter)
                history = await self.chat_repo.get_messages(
                    user_id=user_id,
                    conversation_id=conversation_id,
                    limit=50,
                )
                chat_messages: list[ChatMessage] = []
                for msg in history:
                    role = "model" if msg.role == "assistant" else "user"
                    chat_messages.append(ChatMessage(role=role, content=msg.content))

                est_tokens = max(50, count_tokens(clean_content) + 400)
                route_to_ollama, budget_reason = await self._resolve_token_budget_routing(
                    user_id=user_id,
                    estimated_tokens=est_tokens,
                    plan_code=plan_code,
                )

                # 6. Measures latency, calls gemini_adapter.agenerate_chat(...)
                start_time = time.perf_counter()
                with ai_routing_scope(
                    route_to_ollama=route_to_ollama,
                    fallback_reason=budget_reason,
                ):
                    gemini_response = await self.gemini_adapter.agenerate_chat(
                        messages=chat_messages,
                        system_instruction=self.DEFAULT_SYSTEM_INSTRUCTION,
                    )
                latency_ms = int((time.perf_counter() - start_time) * 1000)

                # 7. Saves assistant message in DB
                assistant_msg = await self.chat_repo.add_message(
                    conversation_id=conversation_id,
                    role="assistant",
                    content=gemini_response.text,
                    model_name=gemini_response.model,
                    prompt_tokens=gemini_response.prompt_tokens,
                    completion_tokens=gemini_response.completion_tokens,
                    latency_ms=latency_ms,
                )

                # 8. Logs usage asynchronously via usage_logger.log_ai_call(...)
                try:
                    await self.usage_logger.log_ai_call(
                        user_id=user_id,
                        feature="chat",
                        model_name=gemini_response.model,
                        prompt_tokens=gemini_response.prompt_tokens,
                        completion_tokens=gemini_response.completion_tokens,
                        total_tokens=gemini_response.total_tokens,
                        latency_ms=latency_ms,
                        request_status="success",
                        conversation_id=conversation_id,
                        message_id=assistant_msg.id,
                        provider_used=getattr(gemini_response, "provider_used", None),
                        fallback_reason=getattr(gemini_response, "fallback_reason", None),
                    )
                except TypeError:
                    await self.usage_logger.log_ai_call(
                        user_id=user_id,
                        feature="chat",
                        model_name=gemini_response.model,
                        prompt_tokens=gemini_response.prompt_tokens,
                        completion_tokens=gemini_response.completion_tokens,
                        total_tokens=gemini_response.total_tokens,
                        latency_ms=latency_ms,
                        request_status="success",
                        conversation_id=conversation_id,
                        message_id=assistant_msg.id,
                    )

                # 9. If conversation has default/no title, set short title from first prompt
                if not conv.title or conv.title.strip() in ("", "New Conversation", "Untitled"):
                    first_line = clean_content.splitlines()[0].strip()
                    auto_title = (first_line[:47] + "...") if len(first_line) > 50 else first_line
                    await self.chat_repo.update_conversation_title(
                        user_id=user_id,
                        conversation_id=conversation_id,
                        title=auto_title,
                    )

                # 10. Returns ChatResponseDTO
                return ChatResponseDTO(
                    message=_to_message_dto(assistant_msg),
                    is_ai_generated=True,
                    disclaimer="AI-Generated response. Please verify critical academic information.",
                )
        except (AllAIProvidersUnavailableError, TokenBudgetExceededError) as deg_exc:
            fb_reason = (
                deg_exc.fallback_reason
                if isinstance(deg_exc, AllAIProvidersUnavailableError)
                else "budget_exceeded"
            )
            degraded_notice = (
                "Hệ thống AI hiện đang tạm gián đoạn (Cloud AI & Local Ollama tạm không khả dụng). "
                "Vui lòng thử lại sau ít phút nhé."
            )
            degraded_msg = await self.chat_repo.add_message(
                conversation_id=conversation_id,
                role="assistant",
                content=degraded_notice,
                model_name="edusense-degraded",
                prompt_tokens=0,
                completion_tokens=0,
                latency_ms=0,
            )
            await self.usage_logger.log_ai_call(
                user_id=user_id,
                feature="chat",
                model_name="edusense-degraded",
                prompt_tokens=0,
                completion_tokens=0,
                total_tokens=0,
                latency_ms=0,
                request_status="failed",
                error_message=str(deg_exc),
                conversation_id=conversation_id,
                message_id=degraded_msg.id,
                provider="degraded",
                provider_used="degraded",
                fallback_reason=fb_reason,
            )
            return ChatResponseDTO(
                message=_to_message_dto(degraded_msg, citations=[], provider="degraded"),
                is_ai_generated=False,
                disclaimer=degraded_notice,
                provider="degraded",
                citations=[],
                degraded=True,
                reason=fb_reason,
                degraded_message=degraded_notice,
            )

    def _resolve_rag_provider(self) -> ChatProviderInterface:
        """Build or return configured FailoverChatProvider wrapping Primary & NotebookLM."""
        if self.chat_provider is not None:
            return self.chat_provider
        assert self.retrieval_service is not None
        primary = PrimaryRAGProvider(
            retrieval_service=self.retrieval_service,
            gemini_adapter=self.gemini_adapter,
            sanitizer=self.sanitizer,
            default_system_instruction=self.DEFAULT_SYSTEM_INSTRUCTION,
        )
        return FailoverChatProvider(
            primary_provider=primary,
            fallback_provider=self.notebooklm_provider,
            mapping_repo=self.notebook_mapping_repo,
        )

    async def _load_recent_turns(
        self,
        *,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
        max_turns: int = 5,
    ) -> list[ChatTurn]:
        """Extract the last 3-5 conversation turns (up to 2 * max_turns messages)."""
        max_messages = max(2, max_turns * 2)
        if hasattr(self.chat_repo, "get_messages"):
            all_msgs = await self.chat_repo.get_messages(
                user_id=user_id,
                conversation_id=conversation_id,
                limit=100,
            )
            messages = list(all_msgs[-max_messages:])
        else:
            recent = await self.chat_repo.list_messages(  # type: ignore[attr-defined]
                user_id=user_id,
                conversation_id=conversation_id,
                limit=max_messages,
            )
            messages = list(recent)

        turns: list[ChatTurn] = []
        for msg in messages:
            role: Literal["user", "assistant"] = (
                "assistant" if msg.role == "assistant" else "user"
            )
            if msg.content and msg.content.strip():
                turns.append(ChatTurn(role=role, content=msg.content))
        return turns[-max_messages:]

    async def _handle_session_expired_alert(
        self,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID | None,
        conversation_id: uuid.UUID,
    ) -> None:
        """Record audit_security_events and dispatch daily-deduplicated admin alerts."""
        today_key = datetime.now(UTC).date().isoformat()
        dedup_key = f"notebooklm_session_expired:{today_key}"

        if self.audit_repo is not None:
            try:
                await self.audit_repo.log_security_event(
                    event_type="notebooklm_session_expired",
                    actor_user_id=user_id,
                    severity="critical",
                    details={
                        "course_id": str(course_id) if course_id else None,
                        "conversation_id": str(conversation_id),
                        "reason": "notebooklm_session_expired",
                    },
                )
            except Exception as audit_exc:
                logger.error(
                    "Failed to log audit security event for NotebookLM session expiry: %s",
                    sanitize_error_message(str(audit_exc)),
                )

        admin_users: list[Any] = []
        if self.user_repo is not None:
            try:
                admin_users, _ = await self.user_repo.list_users(
                    page=1,
                    page_size=50,
                    is_active=True,
                    role_name="admin",
                )
            except Exception as user_exc:
                logger.error(
                    "Failed to list admin users for NotebookLM expiry alert: %s",
                    sanitize_error_message(str(user_exc)),
                )

        title = "Cảnh báo: Phiên đăng nhập NotebookLM đã hết hạn"
        body = (
            "Hệ thống phát hiện cookie/session của NotebookLM Fallback đã hết hạn hoặc bị từ chối "
            "(HTTP 401/403). Vui lòng làm mới NOTEBOOKLM_ENCRYPTED_SESSION để khôi phục dịch vụ dự phòng."
        )

        if self.notification_repo is not None and admin_users:
            for admin in admin_users:
                try:
                    exists = await self.notification_repo.exists_by_dedup_key(
                        user_id=admin.id,
                        channel="in_app",
                        deduplication_key=dedup_key,
                    )
                    if not exists:
                        await self.notification_repo.create(
                            user_id=admin.id,
                            notification_type="notebooklm_session_expired",
                            category="ai",
                            title=title,
                            content=body,
                            channel="in_app",
                            deduplication_key=dedup_key,
                            sent_at=datetime.now(UTC),
                            status="sent",
                        )
                except Exception as notif_exc:
                    logger.error(
                        "Failed to create admin in-app notification for NotebookLM alert: %s",
                        sanitize_error_message(str(notif_exc)),
                    )

        # Daily-deduplicated admin email alert
        email_svc = self.email_service or get_email_service(
            test_mode=(settings.app_env == "test")
        )
        configured_admin_email = (getattr(settings, "admin_alert_email", "") or "").strip()
        target_emails: list[str] = []
        if configured_admin_email:
            target_emails.append(configured_admin_email)
        else:
            target_emails.extend(
                a.email for a in admin_users if getattr(a, "email", None)
            )

        if target_emails:
            already_emailed = False
            if self.notification_repo is not None and admin_users:
                try:
                    already_emailed = await self.notification_repo.exists_by_dedup_key(
                        user_id=admin_users[0].id,
                        channel="email",
                        deduplication_key=dedup_key,
                    )
                    if not already_emailed:
                        await self.notification_repo.create(
                            user_id=admin_users[0].id,
                            notification_type="notebooklm_session_expired",
                            category="ai",
                            title=title,
                            content=body,
                            channel="email",
                            deduplication_key=dedup_key,
                            sent_at=datetime.now(UTC),
                            status="sent",
                        )
                except Exception as email_dedup_exc:
                    logger.warning(
                        "Email notification deduplication check failed (%s); using process guard.",
                        sanitize_error_message(str(email_dedup_exc)),
                    )
                    already_emailed = dedup_key in _SENT_DAILY_EMAIL_ALERTS
            else:
                already_emailed = dedup_key in _SENT_DAILY_EMAIL_ALERTS

            if not already_emailed:
                _SENT_DAILY_EMAIL_ALERTS.add(dedup_key)
                for target_email in dict.fromkeys(target_emails):
                    email_svc.send_email_background(
                        to_email=target_email,
                        subject="[EduSense Critical Alert] Phiên NotebookLM Fallback hết hạn",
                        body_text=body,
                    )

    async def _send_rag_message(
        self,
        user_id: uuid.UUID,
        conv: AIConversation,
        clean_content: str,
        plan_code: str,
        document_ids: list[uuid.UUID] | None = None,
        chapter_id: uuid.UUID | None = None,
    ) -> ChatResponseDTO:
        """Execute document-grounded RAG workflow with Failover & Graceful Degradation."""
        conversation_id = conv.id

        # Task 4.3: Verify course ownership BEFORE touching any provider
        await self._verify_course_access(user_id=user_id, course_id=conv.course_id)

        # Task 4.3: Extract last 3-5 conversation turns BEFORE inserting current user message
        history_turns = await self._load_recent_turns(
            user_id=user_id,
            conversation_id=conversation_id,
            max_turns=5,
        )

        # Save student user message in DB once
        await self.chat_repo.add_message(
            conversation_id=conversation_id,
            role="user",
            content=clean_content,
        )

        if not conv.title or conv.title.strip() in ("", "New Conversation", "Untitled"):
            first_line = clean_content.splitlines()[0].strip()
            auto_title = (first_line[:47] + "...") if len(first_line) > 50 else first_line
            await self.chat_repo.update_conversation_title(
                user_id=user_id,
                conversation_id=conversation_id,
                title=auto_title,
            )

        provider = self._resolve_rag_provider()

        effective_doc_ids = document_ids
        effective_system_instruction = self.DEFAULT_SYSTEM_INSTRUCTION
        effective_query = clean_content

        if chapter_id is not None and conv.course_id is not None:
            session = getattr(self.chat_repo, "session", None)
            if session is not None:
                from app.repositories.chapter_repo import ChapterRepository

                chap_repo = ChapterRepository(session)
                target_chapter = await chap_repo.get_by_course_and_id(
                    course_id=conv.course_id,
                    chapter_id=chapter_id,
                    user_id=user_id,
                )
                if target_chapter is not None:
                    if not effective_doc_ids and target_chapter.source_document_id is not None:
                        effective_doc_ids = [target_chapter.source_document_id]
                    effective_system_instruction = (
                        f"{self.DEFAULT_SYSTEM_INSTRUCTION}\n\n"
                        f"PHẠM VI CHƯƠNG ĐANG HỎI: Học viên đang hỏi riêng về "
                        f"'Chương {target_chapter.chapter_index}: {target_chapter.title}'. "
                        f"Hãy ưu tiên trả lời bám sát nội dung kiến thức của chương này."
                    )
                    effective_query = (
                        f"[Chương {target_chapter.chapter_index}: {target_chapter.title}] "
                        f"{clean_content}"
                    )

        try:
            # Atomic quota reservation (auto-refunded if both Primary & NotebookLM fail)
            async with self.quota_service.reserve(user_id=user_id, plan_code=plan_code):
                est_tokens = max(100, count_tokens(effective_query) + 800)
                route_to_ollama, budget_reason = await self._resolve_token_budget_routing(
                    user_id=user_id,
                    estimated_tokens=est_tokens,
                    plan_code=plan_code,
                )
                start_time = time.perf_counter()
                with ai_routing_scope(
                    route_to_ollama=route_to_ollama,
                    fallback_reason=budget_reason,
                ):
                    try:
                        provider_result = await provider.generate_reply(
                            user_id=user_id,
                            course_id=conv.course_id,
                            query=effective_query,
                            history=history_turns,
                            document_ids=effective_doc_ids,
                            system_instruction=effective_system_instruction,
                            chapter_id=chapter_id,  # type: ignore[call-arg]
                        )
                    except TypeError:
                        provider_result = await provider.generate_reply(
                            user_id=user_id,
                            course_id=conv.course_id,
                            query=effective_query,
                            history=history_turns,
                            document_ids=effective_doc_ids,
                            system_instruction=effective_system_instruction,
                        )
                total_latency_ms = int((time.perf_counter() - start_time) * 1000)

                if not provider_result.has_relevant_context:
                    abstain_breakdown = {
                        "retrieval_score": 0.0,
                        "top_retrieval_score": 0.0,
                        "grounding_score": 0.0,
                        "gate_decision": "abstain",
                    }
                    try:
                        assistant_msg = await self.chat_repo.add_message(
                            conversation_id=conversation_id,
                            role="assistant",
                            content=provider_result.raw_text,
                            model_name=provider_result.model_name,
                            prompt_tokens=0,
                            completion_tokens=0,
                            latency_ms=total_latency_ms,
                            confidence_score=0.0,
                            confidence_level="low",
                            confidence_breakdown=abstain_breakdown,
                            gate_decision="abstain",
                        )
                    except TypeError:
                        assistant_msg = await self.chat_repo.add_message(
                            conversation_id=conversation_id,
                            role="assistant",
                            content=provider_result.raw_text,
                            model_name=provider_result.model_name,
                            prompt_tokens=0,
                            completion_tokens=0,
                            latency_ms=total_latency_ms,
                        )
                    await self.usage_logger.log_ai_call(
                        user_id=user_id,
                        feature="rag",
                        model_name=provider_result.model_name,
                        prompt_tokens=0,
                        completion_tokens=0,
                        total_tokens=0,
                        latency_ms=total_latency_ms,
                        request_status="success",
                        conversation_id=conversation_id,
                        message_id=assistant_msg.id,
                        confidence_score=0.0,
                        confidence_level="low",
                        confidence_breakdown=abstain_breakdown,
                    )
                    return ChatResponseDTO(
                        message=_to_message_dto(
                            assistant_msg,
                            citations=[],
                            provider=provider_result.provider,
                        ),
                        is_ai_generated=True,
                        disclaimer="AI-Generated response based on document retrieval.",
                        provider=provider_result.provider,
                        citations=[],
                        degraded=False,
                        confidence_score=0.0,
                        confidence_level="low",
                        confidence_breakdown=abstain_breakdown,
                        gate_decision="abstain",
                    )

                gate_decision = getattr(provider_result, "gate_decision", "answer") or "answer"
                try:
                    normalized = await self.response_normalizer.normalize(
                        raw_text=provider_result.raw_text,
                        provider=provider_result.provider,
                        retrieved_chunks=provider_result.retrieved_chunks,
                        raw_references=provider_result.raw_references,
                        gate_decision=gate_decision,
                    )
                except TypeError:
                    normalized = await self.response_normalizer.normalize(
                        raw_text=provider_result.raw_text,
                        provider=provider_result.provider,
                        retrieved_chunks=provider_result.retrieved_chunks,
                        raw_references=provider_result.raw_references,
                    )

                conf_score = getattr(normalized, "confidence_score", None)
                conf_level = getattr(normalized, "confidence_level", None)
                conf_breakdown = getattr(normalized, "confidence_breakdown", None)

                try:
                    assistant_msg = await self.chat_repo.add_message(
                        conversation_id=conversation_id,
                        role="assistant",
                        content=normalized.content,
                        model_name=provider_result.model_name,
                        prompt_tokens=provider_result.prompt_tokens,
                        completion_tokens=provider_result.completion_tokens,
                        latency_ms=total_latency_ms,
                        confidence_score=conf_score,
                        confidence_level=conf_level,
                        confidence_breakdown=conf_breakdown,
                        gate_decision=gate_decision,
                    )
                except TypeError:
                    assistant_msg = await self.chat_repo.add_message(
                        conversation_id=conversation_id,
                        role="assistant",
                        content=normalized.content,
                        model_name=provider_result.model_name,
                        prompt_tokens=provider_result.prompt_tokens,
                        completion_tokens=provider_result.completion_tokens,
                        latency_ms=total_latency_ms,
                    )

                if (
                    normalized.verified_citations
                    and self.grounding_checker is not None
                    and self.grounding_checker.citation_repo is not None
                ):
                    citation_records = [
                        {
                            "chunk_id": vc.chunk_id,
                            "citation_order": vc.citation_order,
                            "relevance_score": vc.relevance_score,
                            "quoted_text": vc.quoted_text,
                        }
                        for vc in normalized.verified_citations
                    ]
                    await self.grounding_checker.citation_repo.create_citations(
                        message_id=assistant_msg.id,
                        citations_data=citation_records,
                    )

                try:
                    await self.usage_logger.log_ai_call(
                        user_id=user_id,
                        feature="rag",
                        model_name=provider_result.model_name,
                        prompt_tokens=provider_result.prompt_tokens,
                        completion_tokens=provider_result.completion_tokens,
                        total_tokens=provider_result.total_tokens,
                        latency_ms=total_latency_ms,
                        request_status="success",
                        conversation_id=conversation_id,
                        message_id=assistant_msg.id,
                        confidence_score=conf_score,
                        confidence_level=conf_level,
                        confidence_breakdown=conf_breakdown,
                        provider_used=getattr(provider_result, "provider_used", None),
                        fallback_reason=getattr(provider_result, "fallback_reason", None),
                    )
                except TypeError:
                    await self.usage_logger.log_ai_call(
                        user_id=user_id,
                        feature="rag",
                        model_name=provider_result.model_name,
                        prompt_tokens=provider_result.prompt_tokens,
                        completion_tokens=provider_result.completion_tokens,
                        total_tokens=provider_result.total_tokens,
                        latency_ms=total_latency_ms,
                        request_status="success",
                        conversation_id=conversation_id,
                        message_id=assistant_msg.id,
                    )

                citation_dtos = [_to_citation_dto(c) for c in normalized.citations]
                return ChatResponseDTO(
                    message=_to_message_dto(
                        assistant_msg,
                        citations=citation_dtos,
                        provider=normalized.provider,
                    ),
                    is_ai_generated=True,
                    disclaimer="AI-Generated response grounded in study documents.",
                    provider=normalized.provider,
                    citations=citation_dtos,
                    degraded=False,
                    confidence_score=conf_score,
                    confidence_level=conf_level,
                    confidence_breakdown=conf_breakdown,
                    gate_decision=gate_decision,
                )

        except (AllAIProvidersUnavailableError, TokenBudgetExceededError) as deg_exc:
            # YC 12 & 13 Tier 4 Graceful Degradation: Return direct Vector DB excerpts (HTTP 200)
            fb_reason = (
                deg_exc.fallback_reason
                if isinstance(deg_exc, AllAIProvidersUnavailableError)
                else "budget_exceeded"
            )
            retrieved_chunks: list[RetrievedChunk] = list(
                getattr(deg_exc, "retrieved_chunks", None) or []
            )
            if not retrieved_chunks and self.retrieval_service is not None:
                try:
                    fallback_ret = await self.retrieval_service.retrieve_context(
                        user_id=user_id,
                        query=effective_query,
                        document_ids=effective_doc_ids,
                        course_id=conv.course_id,
                        chapter_id=chapter_id,
                        min_similarity=0.0,
                    )
                    retrieved_chunks = list(fallback_ret.chunks)
                except Exception:
                    retrieved_chunks = []

            degraded_content, citation_dtos, degraded_notice = self._build_rag_degraded_excerpts(
                retrieved_chunks, fb_reason
            )
            degraded_msg = await self.chat_repo.add_message(
                conversation_id=conversation_id,
                role="assistant",
                content=degraded_content,
                model_name="edusense-degraded",
                prompt_tokens=0,
                completion_tokens=0,
                latency_ms=0,
            )
            if (
                citation_dtos
                and self.grounding_checker is not None
                and self.grounding_checker.citation_repo is not None
            ):
                try:
                    await self.grounding_checker.citation_repo.create_citations(
                        message_id=degraded_msg.id,
                        citations_data=[
                            {
                                "chunk_id": c.chunk_id,
                                "citation_order": c.citation_order,
                                "relevance_score": c.relevance_score,
                                "quoted_text": c.excerpt,
                            }
                            for c in citation_dtos
                        ],
                    )
                except Exception:
                    logger.warning("Failed to persist citations on degraded RAG response.")

            await self.usage_logger.log_ai_call(
                user_id=user_id,
                feature="rag",
                model_name="edusense-degraded",
                prompt_tokens=0,
                completion_tokens=0,
                total_tokens=0,
                latency_ms=0,
                request_status="failed",
                error_message=str(deg_exc),
                conversation_id=conversation_id,
                message_id=degraded_msg.id,
                provider="degraded",
                provider_used="degraded",
                fallback_reason=fb_reason,
            )
            return ChatResponseDTO(
                message=_to_message_dto(
                    degraded_msg,
                    citations=citation_dtos,
                    provider="degraded",
                ),
                is_ai_generated=False,
                disclaimer=degraded_notice,
                provider="degraded",
                citations=citation_dtos,
                degraded=True,
                reason=fb_reason,
                degraded_message=degraded_notice,
            )

        except NotebookLMError as nlm_exc:
            # Task 4.4: GlobalChatExceptionHandler after quota_service.reserve() refunded quota
            def _open_nlm_circuit() -> None:
                if self.notebooklm_provider is not None:
                    self.notebooklm_provider.open_circuit()

            async def _on_session_expired() -> None:
                await self._handle_session_expired_alert(
                    user_id=user_id,
                    course_id=conv.course_id,
                    conversation_id=conversation_id,
                )

            def _on_not_synced() -> None:
                if conv.course_id is not None:
                    self.sync_dispatcher(
                        course_id=conv.course_id,
                        user_id=user_id,
                        action="upsert",
                        high_priority=True,
                        idempotency_suffix=uuid.uuid4().hex[:8],
                    )

            spec = await GlobalChatExceptionHandler.handle(
                nlm_exc,
                on_quota_or_service=_open_nlm_circuit,
                on_session_expired=_on_session_expired,
                on_not_synced=_on_not_synced,
            )

            degraded_msg = await self.chat_repo.add_message(
                conversation_id=conversation_id,
                role="assistant",
                content=spec.degraded_message,
                model_name="edusense-degraded",
                prompt_tokens=0,
                completion_tokens=0,
                latency_ms=0,
            )
            return ChatResponseDTO(
                message=_to_message_dto(
                    degraded_msg,
                    citations=[],
                    provider="notebooklm_fallback",
                ),
                is_ai_generated=False,
                disclaimer=spec.degraded_message,
                provider="notebooklm_fallback",
                citations=[],
                degraded=True,
                reason=spec.reason,
                degraded_message=spec.degraded_message,
            )


# ---------------------------------------------------------------------------
# Dependency Provider
# ---------------------------------------------------------------------------


def get_chat_service(
    chat_repo: Annotated[ChatRepository, Depends(get_chat_repo)],
    gemini_adapter: Annotated[GeminiAdapter, Depends(get_gemini_adapter)],
    quota_service: Annotated[AIQuotaService, Depends(get_quota_service)],
    usage_logger: Annotated[AIUsageLogger, Depends(get_ai_usage_logger)],
    retrieval_service: Annotated[RetrievalService, Depends(get_retrieval_service)],
    sanitizer: Annotated[PromptSanitizer, Depends(get_prompt_sanitizer)],
    grounding_checker: Annotated[GroundingChecker, Depends(get_grounding_checker)],
    course_repo: Annotated[CourseRepository, Depends(get_course_repo)],
    notebook_mapping_repo: Annotated[
        NotebookMappingRepository, Depends(get_notebook_mapping_repo)
    ],
    audit_repo: Annotated[AuditRepository, Depends(get_audit_repo)],
    notification_repo: Annotated[NotificationRepository, Depends(get_notification_repo)],
    user_repo: Annotated[UserRepository, Depends(get_user_repo)],
    token_budget_service: Annotated[TokenBudgetService, Depends(get_token_budget_service)],
) -> ChatService:
    """FastAPI dependency provider for ChatService with fully resolved dependencies."""
    return ChatService(
        chat_repo=chat_repo,
        gemini_adapter=gemini_adapter,
        quota_service=quota_service,
        usage_logger=usage_logger,
        retrieval_service=retrieval_service,
        sanitizer=sanitizer,
        grounding_checker=grounding_checker,
        course_repo=course_repo,
        notebook_mapping_repo=notebook_mapping_repo,
        notebooklm_provider=get_notebooklm_provider(),
        audit_repo=audit_repo,
        notification_repo=notification_repo,
        user_repo=user_repo,
        email_service=get_email_service(test_mode=(settings.app_env == "test")),
        token_budget_service=token_budget_service,
    )


__all__ = [
    "ChatResponseDTO",
    "ChatService",
    "ChatServiceError",
    "CitationDTO",
    "ConversationDTO",
    "ConversationNotFoundError",
    "CourseAccessDeniedError",
    "InvalidMessageError",
    "MessageDTO",
    "QuotaExceededError",
    "QuotaServiceUnavailableError",
    "get_chat_service",
]

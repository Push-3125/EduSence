"""Pydantic request and response schemas for chat API."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator
from pydantic_core import PydanticCustomError


class ConversationCreateRequest(BaseModel):
    """Payload schema for initiating a new AI conversation."""

    title: str | None = Field(
        default=None,
        max_length=255,
        description="Optional title for the conversation",
    )
    course_id: uuid.UUID | None = Field(
        default=None,
        description="Optional linked university course UUID",
    )
    conversation_type: str = Field(
        default="general",
        pattern="^(general|rag)$",
        description="Type of conversation ('general' or 'rag')",
    )

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str | None) -> str | None:
        """Strip surrounding whitespace from optional title."""
        if value is not None:
            stripped = value.strip()
            return stripped or None
        return None


class ConversationUpdateTitleRequest(BaseModel):
    """Payload schema for renaming conversation title."""

    title: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Updated conversation title",
    )

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        """Ensure title is not empty or whitespace only."""
        stripped = value.strip()
        if not stripped:
            raise PydanticCustomError(
                "value_error", "Conversation title cannot be empty or whitespace."
            )
        return stripped


class SendMessageRequest(BaseModel):
    """Payload schema for sending a user message to an AI conversation."""

    content: str = Field(
        ...,
        min_length=1,
        description="Student prompt / message text",
    )
    document_ids: list[uuid.UUID] | None = Field(
        default=None,
        description="Optional list of document UUIDs for scoping RAG retrieval",
    )
    chapter_id: uuid.UUID | None = Field(
        default=None,
        description="Optional chapter UUID for scoping RAG retrieval to a specific chapter",
    )

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        """Ensure prompt content is not empty or whitespace only."""
        stripped = value.strip()
        if not stripped:
            raise PydanticCustomError(
                "value_error", "Message content cannot be empty or whitespace."
            )
        return stripped


class CitationData(BaseModel):
    """Standardized source citation metadata attached to AI chat responses."""

    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    page_number: int | None = None
    excerpt: str | None = None
    relevance_score: float = 0.0
    citation_order: int = 1


class MessageData(BaseModel):
    """Data payload for an individual message exchange."""

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    model_name: str | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int | None = None
    created_at: datetime
    citations: list[CitationData] = Field(default_factory=list)
    provider: str | None = None
    confidence_score: float | None = None
    confidence_level: str | None = None
    confidence_breakdown: dict[str, Any] | None = None
    gate_decision: str | None = None


class ConversationData(BaseModel):
    """Data payload representing conversation header and summary."""

    id: uuid.UUID
    user_id: uuid.UUID
    title: str | None = None
    course_id: uuid.UUID | None = None
    conversation_type: str = "general"
    created_at: datetime
    updated_at: datetime
    message_count: int = 0
    last_message_preview: str | None = None


class ConversationWithMessagesData(BaseModel):
    """Data payload representing a full conversation with message history."""

    conversation: ConversationData
    messages: list[MessageData]


class ChatResponseData(BaseModel):
    """Data payload for AI assistant response with transparency labels."""

    message: MessageData
    is_ai_generated: bool = True
    disclaimer: str = (
        "AI-Generated response. Please verify critical academic information."
    )
    provider: str | None = None
    citations: list[CitationData] = Field(default_factory=list)
    degraded: bool = False
    reason: str | None = None
    degraded_message: str | None = None
    confidence_score: float | None = None
    confidence_level: str | None = None
    confidence_breakdown: dict[str, Any] | None = None
    gate_decision: str | None = None


class ConversationResponse(BaseModel):
    """Standardized API single conversation success response envelope."""

    success: bool = True
    data: ConversationData
    message: str = "Conversation operation successful."


class ConversationListData(BaseModel):
    """Data payload for paginated conversation listings."""

    items: list[ConversationData]
    total: int
    skip: int
    limit: int


class ConversationListResponse(BaseModel):
    """Standardized API paginated conversation list response envelope."""

    success: bool = True
    data: ConversationListData
    message: str = "Conversations retrieved successfully."


class ConversationDetailResponse(BaseModel):
    """Standardized API full conversation details with messages response envelope."""

    success: bool = True
    data: ConversationWithMessagesData
    message: str = "Conversation retrieved successfully."


class SendMessageResponse(BaseModel):
    """Standardized API response envelope for AI message generation."""

    success: bool = True
    data: ChatResponseData
    message: str = "Response generated successfully."


class ChatActionResponse(BaseModel):
    """Standardized API mutation action success response envelope."""

    success: bool = True
    message: str


__all__ = [
    "ConversationCreateRequest",
    "ConversationUpdateTitleRequest",
    "SendMessageRequest",
    "CitationData",
    "MessageData",
    "ConversationData",
    "ConversationWithMessagesData",
    "ChatResponseData",
    "ConversationResponse",
    "ConversationListData",
    "ConversationListResponse",
    "ConversationDetailResponse",
    "SendMessageResponse",
    "ChatActionResponse",
]

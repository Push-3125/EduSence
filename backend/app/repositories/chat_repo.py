"""Chat repository and SQLAlchemy models for AI conversations and message history (US 2.12 / US 2.13).

Enforces:
- Invariant 6: Strict Tenant Isolation. Every query filters by user_id.
- Invariant 2: Repository layer isolated from presentation and routers.
- Schema alignment: matches baseline PostgreSQL schema for ai_conversations and ai_messages.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import set_committed_value

from app.core.database import get_db
from app.models.chat import AIConversation, AIMessage


class ChatRepository:
    """Repository handling database operations for AI conversations and messages."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_conversation(
        self,
        user_id: uuid.UUID,
        title: str | None = None,
        course_id: uuid.UUID | None = None,
        conversation_type: str = "general",
    ) -> AIConversation:
        """Create and persist a new AI conversation for the authenticated user.

        Args:
            user_id: Student user UUID.
            title: Optional conversation title.
            course_id: Optional course reference UUID.
            conversation_type: 'general' or 'rag'.

        Returns:
            Created AIConversation instance.
        """
        conversation = AIConversation(
            user_id=user_id,
            title=title.strip() if title else None,
            course_id=course_id,
            conversation_type=conversation_type,
        )
        self.session.add(conversation)
        await self.session.commit()
        await self.session.refresh(conversation)
        set_committed_value(conversation, "messages", [])
        return conversation

    async def get_conversation(
        self,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
    ) -> AIConversation | None:
        """Fetch a conversation strictly ensuring tenant isolation by user_id.

        Args:
            user_id: Authenticated user UUID.
            conversation_id: Conversation UUID.

        Returns:
            AIConversation if found and owned by user, else None.
        """
        stmt = (
            select(AIConversation)
            .options(selectinload(AIConversation.messages))
            .where(
                AIConversation.id == conversation_id,
                AIConversation.user_id == user_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_conversations(
        self,
        user_id: uuid.UUID,
        skip: int = 0,
        limit: int = 50,
        course_id: uuid.UUID | None = None,
    ) -> tuple[list[AIConversation], int]:
        """List paginated conversations for a user with total count.

        Args:
            user_id: Authenticated user UUID.
            skip: Offset number of items.
            limit: Maximum items to return.
            course_id: Optional course filter.

        Returns:
            Tuple of (list of AIConversation, total_count).
        """
        count_stmt = select(func.count(AIConversation.id)).where(
            AIConversation.user_id == user_id
        )
        if course_id is not None:
            count_stmt = count_stmt.where(AIConversation.course_id == course_id)
        total = await self.session.scalar(count_stmt) or 0

        # Compute message count and truncated last-message preview in SQL instead of
        # eager-loading every AIMessage row across 50 conversations (P5.4 [M5]).
        msg_count_subq = (
            select(func.count(AIMessage.id))
            .where(AIMessage.conversation_id == AIConversation.id)
            .correlate(AIConversation)
            .scalar_subquery()
        )
        last_preview_subq = (
            select(func.substr(AIMessage.content, 1, 200))
            .where(AIMessage.conversation_id == AIConversation.id)
            .correlate(AIConversation)
            .order_by(AIMessage.created_at.desc(), AIMessage.id.desc())
            .limit(1)
            .scalar_subquery()
        )

        query = select(
            AIConversation,
            msg_count_subq.label("message_count"),
            last_preview_subq.label("last_message_preview"),
        ).where(AIConversation.user_id == user_id)
        if course_id is not None:
            query = query.where(AIConversation.course_id == course_id)

        query = query.order_by(AIConversation.updated_at.desc()).offset(skip).limit(limit)
        result = await self.session.execute(query)
        conversations: list[AIConversation] = []
        for conv, msg_count, last_content in result.all():
            conv.__dict__["_summary_message_count"] = int(msg_count or 0)
            conv.__dict__["_summary_last_preview"] = last_content
            conversations.append(conv)
        return conversations, total

    async def update_conversation_title(
        self,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
        title: str,
    ) -> AIConversation | None:
        """Update conversation title while enforcing ownership.

        Args:
            user_id: Authenticated user UUID.
            conversation_id: Conversation UUID.
            title: New conversation title.

        Returns:
            Updated AIConversation if found and owned, else None.
        """
        conversation = await self.get_conversation(
            user_id=user_id, conversation_id=conversation_id
        )
        if conversation is None:
            return None

        conversation.title = title.strip()
        conversation.updated_at = datetime.now(UTC)
        await self.session.commit()
        await self.session.refresh(conversation)
        return conversation

    async def delete_conversation(
        self,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
    ) -> bool:
        """Delete conversation and all its messages (cascade) enforcing ownership.

        Args:
            user_id: Authenticated user UUID.
            conversation_id: Conversation UUID.

        Returns:
            True if deleted, False if not found or unauthorized.
        """
        conversation = await self.get_conversation(
            user_id=user_id, conversation_id=conversation_id
        )
        if conversation is None:
            return False

        await self.session.delete(conversation)
        await self.session.commit()
        return True

    async def delete_empty_conversations(
        self,
        user_id: uuid.UUID,
        min_age_seconds: int = 30,
    ) -> int:
        """Delete empty conversations (0 messages) owned by user."""
        stmt = delete(AIConversation).where(
            AIConversation.user_id == user_id,
            ~AIConversation.messages.any(),
        )
        if min_age_seconds > 0:
            cutoff = datetime.now(UTC) - timedelta(seconds=min_age_seconds)
            stmt = stmt.where(AIConversation.created_at < cutoff)
        res = await self.session.execute(stmt)
        await self.session.commit()
        return int(getattr(res, "rowcount", 0) or 0)

    async def add_message(
        self,
        conversation_id: uuid.UUID,
        role: str,
        content: str,
        model_name: str | None = None,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        latency_ms: int | None = None,
        confidence_score: float | None = None,
        confidence_level: str | None = None,
        confidence_breakdown: dict | None = None,
        gate_decision: str | None = None,
    ) -> AIMessage:
        """Add and persist a message to a conversation, updating conversation updated_at.

        Args:
            conversation_id: Parent conversation UUID.
            role: 'user' or 'assistant'.
            content: Message text content.
            model_name: Optional LLM model identifier.
            prompt_tokens: Token count of prompt.
            completion_tokens: Token count of generated completion.
            latency_ms: Execution latency in ms.

        Returns:
            Created AIMessage instance.
        """
        clean_content = content.strip()
        message = AIMessage(
            conversation_id=conversation_id,
            role=role,
            content=clean_content,
            model_name=model_name,
            prompt_tokens=max(0, prompt_tokens),
            completion_tokens=max(0, completion_tokens),
            latency_ms=max(0, latency_ms) if latency_ms is not None else None,
            confidence_score=confidence_score,
            confidence_level=confidence_level,
            confidence_breakdown=confidence_breakdown,
            gate_decision=gate_decision,
        )
        self.session.add(message)

        # Touch parent conversation updated_at
        stmt = (
            update(AIConversation)
            .where(AIConversation.id == conversation_id)
            .values(updated_at=func.now())
        )
        await self.session.execute(stmt)

        await self.session.commit()
        await self.session.refresh(message)
        return message

    async def get_messages(
        self,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
        limit: int = 100,
    ) -> list[AIMessage]:
        """Get messages belonging to a conversation, strictly verifying ownership.

        Args:
            user_id: Authenticated user UUID.
            conversation_id: Conversation UUID.
            limit: Maximum messages to return.

        Returns:
            List of AIMessage in chronological order (created_at ASC).
        """
        # Audit #17: Fetch the latest `limit` messages (DESC) then reverse to chronological ASC order
        # so conversations with >50 messages never drop message #51+.
        stmt = (
            select(AIMessage)
            .join(AIConversation, AIMessage.conversation_id == AIConversation.id)
            .where(
                AIMessage.conversation_id == conversation_id,
                AIConversation.user_id == user_id,
            )
            .order_by(AIMessage.created_at.desc(), AIMessage.id.desc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        rows = list(result.scalars().all())
        rows.reverse()
        return rows


async def get_chat_repo(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ChatRepository:
    """FastAPI dependency provider for ChatRepository."""
    return ChatRepository(session=session)


__all__ = [
    "AIConversation",
    "AIMessage",
    "ChatRepository",
    "get_chat_repo",
]

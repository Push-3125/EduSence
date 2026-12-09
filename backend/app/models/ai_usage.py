"""SQLAlchemy ORM models for ai_usage domain."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class AIUsageLog(Base):
    """AIUsageLog model representing ai_usage_logs table for token tracking and telemetry."""

    __tablename__ = "ai_usage_logs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ai_conversations.id", ondelete="SET NULL"),
        nullable=True,
    )
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ai_messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    feature: Mapped[str] = mapped_column(String(30), nullable=False)
    provider: Mapped[str] = mapped_column(String(50), nullable=False, default="google")
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_cost: Mapped[Decimal] = mapped_column(
        Numeric(12, 6), nullable=False, default=Decimal("0.0")
    )
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    request_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="success"
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence_level: Mapped[str | None] = mapped_column(String(20), nullable=True)
    confidence_breakdown: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    provider_used: Mapped[str | None] = mapped_column(String(50), nullable=True)
    fallback_reason: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("idx_ai_usage_logs_user_created", "user_id", text("created_at DESC")),
        Index("idx_ai_usage_logs_conversation_id", "conversation_id"),
        Index("idx_ai_usage_logs_message_id", "message_id"),
        Index("idx_ai_usage_logs_feature_created", "feature", text("created_at DESC")),
        Index("idx_ai_usage_logs_created_status", text("created_at DESC"), "request_status"),
        Index("idx_ai_usage_logs_status_created", "request_status", text("created_at DESC")),
        CheckConstraint(
            "prompt_tokens >= 0 AND completion_tokens >= 0 AND total_tokens >= 0 "
            "AND total_tokens = prompt_tokens + completion_tokens",
            name="ck_ai_usage_logs_tokens",
        ),
        CheckConstraint("estimated_cost >= 0", name="ck_ai_usage_logs_cost"),
        CheckConstraint("latency_ms IS NULL OR latency_ms >= 0", name="ck_ai_usage_logs_latency"),
        CheckConstraint(
            "request_status IN ('success', 'failed', 'timeout', 'rejected')",
            name="ck_ai_usage_logs_status",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<AIUsageLog id={self.id} user_id={self.user_id} feature='{self.feature}' "
            f"model='{self.model_name}' total_tokens={self.total_tokens} status='{self.request_status}'>"
        )


__all__ = [
    "AIUsageLog",
]

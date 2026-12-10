"""SQLAlchemy ORM models for payment domain."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CHAR,
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.user import SubscriptionPlan, User


class Subscription(Base):
    """User subscription lifecycle entity representing subscriptions table."""

    __tablename__ = "subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("subscription_plans.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(20), default="pending", nullable=False
    )
    starts_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    ends_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    activated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relationships
    user: Mapped[User] = relationship("User", foreign_keys=[user_id], lazy="select")
    plan: Mapped[SubscriptionPlan] = relationship(
        "SubscriptionPlan", foreign_keys=[plan_id], lazy="selectin"
    )
    transactions: Mapped[list[PaymentTransaction]] = relationship(
        "PaymentTransaction",
        back_populates="subscription",
        lazy="select",
    )

    __table_args__ = (
        Index(
            "uq_subscriptions_one_active_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
        Index("idx_subscriptions_status_ends_at", "status", "ends_at"),
        Index("idx_subscriptions_user_status_ends", "user_id", "status", "ends_at"),
        Index("idx_subscriptions_plan_id", "plan_id"),
    )


class PaymentTransaction(Base):
    """Payment transaction model for SePay payment tracking."""

    __tablename__ = "payment_transactions"

    __table_args__ = (
        UniqueConstraint(
            "sepay_transaction_id",
            name="uq_payment_transactions_sepay_id",
        ),
        CheckConstraint(
            "status IN ('pending', 'completed', 'failed', 'refunded', 'needs_review')",
            name="ck_payment_transactions_status",
        ),
        Index("idx_payment_transactions_user_created", "user_id", text("created_at DESC")),
        Index(
            "uq_payment_transactions_reference_code",
            "reference_code",
            unique=True,
            postgresql_where=text("reference_code IS NOT NULL"),
        ),
        Index("idx_payment_transactions_subscription_id", "subscription_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    subscription_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("subscriptions.id", ondelete="SET NULL"),
        nullable=True,
    )
    provider: Mapped[str] = mapped_column(
        String(30), default="sepay", nullable=False
    )
    sepay_transaction_id: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    reference_code: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    amount_vnd: Mapped[int] = mapped_column(
        BigInteger, nullable=False
    )
    currency: Mapped[str] = mapped_column(
        CHAR(3), server_default="VND", default="VND", nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(20), default="pending", nullable=False
    )
    provider_payload: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )
    webhook_received_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    paid_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    amount_received_vnd: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True
    )
    amount_overpaid_vnd: Mapped[int] = mapped_column(
        BigInteger, default=0, nullable=False
    )
    review_reason: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )
    refund_status: Mapped[str | None] = mapped_column(
        String(30), nullable=True
    )

    # Relationships
    user: Mapped[User] = relationship("User", foreign_keys=[user_id], lazy="select")
    subscription: Mapped[Subscription | None] = relationship(
        "Subscription",
        back_populates="transactions",
        foreign_keys=[subscription_id],
        lazy="selectin",
    )


class PaymentWebhookEvent(Base):
    """Payment webhook event ledger model for auditing, idempotency, and recovery."""

    __tablename__ = "payment_webhook_events"

    __table_args__ = (
        UniqueConstraint(
            "provider",
            "sepay_transaction_id",
            name="uq_payment_webhook_events_provider_sepay_id",
        ),
        CheckConstraint(
            "status IN ('pending', 'processing', 'processed', 'ignored', 'needs_review', 'failed')",
            name="ck_payment_webhook_events_status",
        ),
        Index("ix_payment_webhook_events_status", "status"),
        Index("ix_payment_webhook_events_reference_code", "reference_code"),
        Index("ix_payment_webhook_events_transaction_id", "transaction_id"),
        Index("ix_payment_webhook_events_created_at", text("created_at DESC")),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    provider: Mapped[str] = mapped_column(
        String(30), default="sepay", nullable=False
    )
    sepay_transaction_id: Mapped[str] = mapped_column(
        String(255), nullable=False
    )
    reference_code: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    transfer_amount: Mapped[int] = mapped_column(
        BigInteger, nullable=False
    )
    transfer_type: Mapped[str] = mapped_column(
        String(20), nullable=False
    )
    transaction_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    raw_payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False
    )
    filtered_headers: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(30), default="pending", nullable=False
    )
    outcome: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("payment_transactions.id", ondelete="SET NULL"),
        nullable=True,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    error_message: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    retry_count: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    locked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Relationships
    transaction: Mapped[PaymentTransaction | None] = relationship(
        "PaymentTransaction", foreign_keys=[transaction_id], lazy="select"
    )
    user: Mapped[User | None] = relationship(
        "User", foreign_keys=[user_id], lazy="select"
    )


__all__ = [
    "Subscription",
    "PaymentTransaction",
    "PaymentWebhookEvent",
]

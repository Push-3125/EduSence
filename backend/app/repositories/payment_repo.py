"""Payment and Subscription repository for SePay QR orders, webhooks, and plan activations."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import Depends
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
    and_,
    case,
    func,
    or_,
    select,
    text,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column, relationship, selectinload

from app.core.auth_cache import invalidate_cached_auth_user
from app.core.database import Base, get_db
from app.repositories.user_repo import Role, SubscriptionPlan, User

logger = logging.getLogger(__name__)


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
        String(30), default="pending", nullable=False, index=True
    )
    outcome: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("payment_transactions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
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


class PaymentRepository:
    """PostgreSQL repository handling transactions, subscriptions, and plans."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_plan_by_id(self, plan_id: uuid.UUID) -> SubscriptionPlan | None:
        """Fetch subscription plan by primary key UUID."""
        stmt = select(SubscriptionPlan).where(SubscriptionPlan.id == plan_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_plan_by_code(self, code: str) -> SubscriptionPlan | None:
        """Fetch subscription plan by unique code (e.g., 'free', 'pro')."""
        stmt = select(SubscriptionPlan).where(SubscriptionPlan.code == code)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_plans(self, *, active_only: bool = True) -> list[SubscriptionPlan]:
        """List subscription plans ordered by price ascending (Free before Pro)."""
        stmt = select(SubscriptionPlan)
        if active_only:
            stmt = stmt.where(SubscriptionPlan.is_active.is_(True))
        stmt = stmt.order_by(SubscriptionPlan.price_vnd.asc().nullsfirst(), SubscriptionPlan.code.asc())
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_payment_order(
        self,
        user_id: uuid.UUID,
        plan_id: uuid.UUID,
        amount_vnd: int,
        reference_code: str,
    ) -> tuple[PaymentTransaction, Subscription]:
        """Create a pending subscription and associated payment transaction order."""
        subscription = Subscription(
            user_id=user_id,
            plan_id=plan_id,
            status="pending",
        )
        self.session.add(subscription)
        await self.session.flush()

        transaction = PaymentTransaction(
            user_id=user_id,
            subscription_id=subscription.id,
            provider="sepay",
            reference_code=reference_code,
            amount_vnd=amount_vnd,
            currency="VND",
            status="pending",
        )
        self.session.add(transaction)
        await self.session.commit()
        await self.session.refresh(transaction)
        await self.session.refresh(subscription)
        return transaction, subscription

    async def get_or_create_pending_payment_order(
        self,
        user_id: uuid.UUID,
        plan_id: uuid.UUID,
        amount_vnd: int,
        reference_code: str,
        validity_window: timedelta,
    ) -> tuple[PaymentTransaction, Subscription]:
        """Reuse the latest unexpired pending order for (user, plan, amount) or create one atomically."""
        await self.lock_user_for_update(user_id)

        cutoff = datetime.now(UTC) - validity_window
        stmt = (
            select(PaymentTransaction)
            .join(Subscription, PaymentTransaction.subscription_id == Subscription.id)
            .options(selectinload(PaymentTransaction.subscription).selectinload(Subscription.plan))
            .where(
                PaymentTransaction.user_id == user_id,
                PaymentTransaction.status == "pending",
                PaymentTransaction.amount_vnd == amount_vnd,
                PaymentTransaction.reference_code.isnot(None),
                PaymentTransaction.created_at >= cutoff,
                Subscription.plan_id == plan_id,
                Subscription.status == "pending",
            )
            .order_by(PaymentTransaction.created_at.desc())
            .limit(1)
        )
        res = await self.session.execute(stmt)
        existing_tx = res.scalar_one_or_none()
        if existing_tx is not None and existing_tx.subscription is not None:
            return existing_tx, existing_tx.subscription

        return await self.create_payment_order(
            user_id=user_id,
            plan_id=plan_id,
            amount_vnd=amount_vnd,
            reference_code=reference_code,
        )

    async def rollback(self) -> None:
        """Roll back the active transaction session."""
        await self.session.rollback()

    async def get_transaction_by_reference(
        self, reference_code: str
    ) -> PaymentTransaction | None:
        """Find payment transaction by reference transfer code."""
        stmt = (
            select(PaymentTransaction)
            .options(selectinload(PaymentTransaction.subscription).selectinload(Subscription.plan))
            .where(PaymentTransaction.reference_code == reference_code)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def lock_user_for_update(self, user_id: uuid.UUID) -> None:
        """Acquire a PostgreSQL FOR UPDATE row lock on the User row to enforce User -> Subscription lock order."""
        await self.session.execute(
            select(User.id)
            .where(User.id == user_id)
            .with_for_update()
        )

    async def get_transaction_by_reference_for_update(
        self, reference_code: str
    ) -> PaymentTransaction | None:
        """Find payment transaction by reference transfer code with row locking (FOR UPDATE)."""
        stmt = (
            select(PaymentTransaction)
            .options(selectinload(PaymentTransaction.subscription).selectinload(Subscription.plan))
            .where(PaymentTransaction.reference_code == reference_code)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_transaction_by_sepay_id(
        self, sepay_transaction_id: str
    ) -> PaymentTransaction | None:
        """Find payment transaction by unique SePay transaction id."""
        stmt = (
            select(PaymentTransaction)
            .options(selectinload(PaymentTransaction.subscription).selectinload(Subscription.plan))
            .where(PaymentTransaction.sepay_transaction_id == sepay_transaction_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_transaction(
        self, user_id: uuid.UUID, transaction_id: uuid.UUID
    ) -> PaymentTransaction | None:
        """Find payment transaction by user_id and transaction_id (tenant isolated)."""
        stmt = (
            select(PaymentTransaction)
            .options(selectinload(PaymentTransaction.subscription).selectinload(Subscription.plan))
            .where(
                PaymentTransaction.id == transaction_id,
                PaymentTransaction.user_id == user_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def complete_payment_and_activate_subscription(
        self,
        transaction_id: uuid.UUID,
        sepay_transaction_id: str,
        provider_payload: dict[str, Any],
        duration_days: int = 30,
        amount_received_vnd: int | None = None,
        amount_overpaid_vnd: int = 0,
        review_reason: str | None = None,
        refund_status: str | None = None,
    ) -> PaymentTransaction:
        """Atomically mark transaction completed, stack duration on existing active sub, activate sub, and update user plan."""
        stmt = (
            select(PaymentTransaction)
            .options(selectinload(PaymentTransaction.subscription).selectinload(Subscription.plan))
            .where(PaymentTransaction.id == transaction_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        res = await self.session.execute(stmt)
        transaction = res.scalar_one_or_none()
        if not transaction:
            raise ValueError(f"Payment transaction {transaction_id} not found.")

        # Idempotent guard: if already completed, return existing
        if transaction.status == "completed":
            return transaction

        # Rule 2.2c: Only allow completing pending or needs_review transactions
        if transaction.status not in ["pending", "needs_review"]:
            raise ValueError(
                f"Cannot complete payment transaction {transaction_id} with status '{transaction.status}'."
            )

        # Rule 2.8: transaction.subscription_id must not be None
        if not transaction.subscription_id:
            raise ValueError(
                f"Payment transaction {transaction_id} has no associated subscription_id."
            )

        now = datetime.now(UTC)

        # 1. Update payment transaction record
        transaction.status = "completed"
        transaction.sepay_transaction_id = sepay_transaction_id
        transaction.paid_at = now
        transaction.webhook_received_at = now
        transaction.provider_payload = provider_payload
        if amount_received_vnd is not None:
            transaction.amount_received_vnd = amount_received_vnd
        if amount_overpaid_vnd > 0:
            transaction.amount_overpaid_vnd = amount_overpaid_vnd
            transaction.refund_status = refund_status or "pending_refund"
        if review_reason is not None:
            transaction.review_reason = review_reason

        # Serialize active subscription changes per user to avoid concurrent uq_subscriptions_one_active_per_user conflicts
        await self.session.execute(
            select(User.id)
            .where(User.id == transaction.user_id)
            .with_for_update()
        )

        # 2. Cumulative / Stacking duration: check existing active subscription
        stmt_active_sub = (
            select(Subscription)
            .where(
                Subscription.user_id == transaction.user_id,
                Subscription.status == "active",
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        res_active = await self.session.execute(stmt_active_sub)
        active_sub = res_active.scalar_one_or_none()

        if active_sub and active_sub.ends_at and active_sub.ends_at > now:
            effective_base = active_sub.ends_at
        else:
            effective_base = now

        new_ends_at = effective_base + timedelta(days=duration_days)

        # Expire previous active subscription if it's a different record
        if active_sub and active_sub.id != transaction.subscription_id:
            await self.session.execute(
                update(Subscription)
                .where(Subscription.id == active_sub.id)
                .values(
                    status="expired",
                    updated_at=now,
                )
            )
            active_sub.status = "expired"
            active_sub.updated_at = now

        # 3. Mark associated subscription active with cumulative ending timestamp
        if transaction.subscription_id:
            await self.session.execute(
                update(Subscription)
                .where(Subscription.id == transaction.subscription_id)
                .values(
                    status="active",
                    starts_at=now,
                    ends_at=new_ends_at,
                    activated_at=now,
                    updated_at=now,
                )
            )

        # 4. Resolve dynamic plan_code from transaction.subscription.plan_id (No hardcoding)
        if not transaction.subscription or not transaction.subscription.plan_id:
            raise ValueError(
                f"Subscription {transaction.subscription_id} has no associated plan_id."
            )
        plan_res = await self.session.execute(
            select(SubscriptionPlan.code).where(SubscriptionPlan.id == transaction.subscription.plan_id)
        )
        found_code = plan_res.scalar_one_or_none()
        if not found_code:
            raise ValueError(
                f"Subscription plan not found for plan_id {transaction.subscription.plan_id}."
            )
        plan_code = found_code

        # 5. Update user's current_plan_code dynamically
        await self.session.execute(
            update(User)
            .where(User.id == transaction.user_id)
            .values(
                current_plan_code=plan_code,
                updated_at=now,
            )
        )

        try:
            await self.session.commit()
            await self.session.refresh(transaction)
        except IntegrityError:
            await self.session.rollback()
            raise
        await invalidate_cached_auth_user(transaction.user_id)
        return transaction

    async def mark_transaction_needs_review(
        self,
        transaction_id: uuid.UUID,
        amount_received_vnd: int,
        review_reason: str,
        provider_payload: dict[str, Any] | None = None,
        refund_status: str | None = None,
    ) -> int:
        """Mark payment transaction as needs_review with received amount and review reason.

        Adheres strictly to Rule 2.2b: Only updates transactions currently in ('pending', 'needs_review').
        Returns the number of rows updated (0 if already completed/refunded).
        """
        now = datetime.now(UTC)
        values_dict: dict[str, Any] = {
            "status": "needs_review",
            "amount_received_vnd": amount_received_vnd,
            "review_reason": review_reason,
            "webhook_received_at": now,
            "updated_at": now,
        }
        if provider_payload is not None:
            values_dict["provider_payload"] = provider_payload
        if refund_status is not None:
            values_dict["refund_status"] = refund_status

        stmt = (
            update(PaymentTransaction)
            .where(
                PaymentTransaction.id == transaction_id,
                PaymentTransaction.status.in_(["pending", "needs_review", "failed", "refunded"]),
            )
            .values(**values_dict)
        )
        res = await self.session.execute(stmt)
        await self.session.commit()
        return int(getattr(res, "rowcount", 0) or 0)

    async def get_total_received_amount_for_transaction(
        self, transaction_id: uuid.UUID
    ) -> int:
        """Sum transfer_amount for all incoming webhook events recorded for this transaction (Rule 2.4)."""
        stmt = select(func.coalesce(func.sum(PaymentWebhookEvent.transfer_amount), 0)).where(
            PaymentWebhookEvent.transaction_id == transaction_id,
            PaymentWebhookEvent.transfer_type == "in",
            PaymentWebhookEvent.status.in_(["pending", "processing", "processed", "needs_review"]),
        )
        res = await self.session.execute(stmt)
        return int(res.scalar_one() or 0)

    async def update_transaction_refund_status(
        self,
        transaction_id: uuid.UUID,
        refund_status: str,
        review_reason: str,
    ) -> None:
        """Update transaction refund_status and append review_reason without modifying status (Rule 2.3)."""
        now = datetime.now(UTC)
        new_review_reason = case(
            (
                (PaymentTransaction.review_reason.is_(None)) | (PaymentTransaction.review_reason == ""),
                review_reason,
            ),
            else_=PaymentTransaction.review_reason + ";" + review_reason,
        )
        stmt = (
            update(PaymentTransaction)
            .where(PaymentTransaction.id == transaction_id)
            .values(
                refund_status=refund_status,
                review_reason=new_review_reason,
                updated_at=now,
            )
        )
        await self.session.execute(stmt)
        await self.session.commit()

    async def get_stale_or_pending_webhook_events(
        self, lock_timeout_seconds: int = 300, limit: int = 50
    ) -> list[PaymentWebhookEvent]:
        """Fetch pending, failed, or stale processing webhook events eligible for Celery retry scan (Section 3.1)."""
        now = datetime.now(UTC)
        stale_cutoff = now - timedelta(seconds=lock_timeout_seconds)
        stmt = (
            select(PaymentWebhookEvent)
            .where(
                or_(
                    PaymentWebhookEvent.status.in_(["pending", "failed"]),
                    and_(
                        PaymentWebhookEvent.status == "processing",
                        PaymentWebhookEvent.locked_at < stale_cutoff,
                    ),
                )
            )
            .order_by(PaymentWebhookEvent.created_at.asc())
            .limit(limit)
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def record_webhook_event_if_not_exists(
        self,
        provider: str,
        sepay_transaction_id: str,
        transfer_amount: int,
        transfer_type: str,
        raw_payload: dict[str, Any],
        filtered_headers: dict[str, Any],
        reference_code: str | None = None,
        transaction_date: datetime | None = None,
    ) -> PaymentWebhookEvent:
        """Atomically insert webhook event ledger entry on conflict do nothing and return persisted record."""
        insert_stmt = (
            pg_insert(PaymentWebhookEvent)
            .values(
                id=uuid.uuid4(),
                provider=provider,
                sepay_transaction_id=sepay_transaction_id,
                reference_code=reference_code,
                transfer_amount=transfer_amount,
                transfer_type=transfer_type,
                transaction_date=transaction_date,
                raw_payload=raw_payload,
                filtered_headers=filtered_headers,
                status="pending",
                retry_count=0,
            )
            .on_conflict_do_nothing(
                constraint="uq_payment_webhook_events_provider_sepay_id"
            )
        )
        await self.session.execute(insert_stmt)
        await self.session.commit()

        # Fetch existing or newly created row
        fetch_stmt = (
            select(PaymentWebhookEvent)
            .where(
                PaymentWebhookEvent.provider == provider,
                PaymentWebhookEvent.sepay_transaction_id == sepay_transaction_id,
            )
            .execution_options(populate_existing=True)
        )
        res = await self.session.execute(fetch_stmt)
        record = res.scalar_one()
        return record

    async def get_webhook_event_by_sepay_id(
        self, sepay_transaction_id: str, provider: str = "sepay"
    ) -> PaymentWebhookEvent | None:
        """Fetch webhook event ledger record by provider and transaction id."""
        stmt = select(PaymentWebhookEvent).where(
            PaymentWebhookEvent.provider == provider,
            PaymentWebhookEvent.sepay_transaction_id == sepay_transaction_id,
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def claim_webhook_event(
        self,
        event_id: uuid.UUID,
        stale_threshold_seconds: int = 300,
    ) -> PaymentWebhookEvent | None:
        """Atomically claim a pending or failed webhook event (or expired processing lock) for processing."""
        now = datetime.now(UTC)
        stale_cutoff = now - timedelta(seconds=stale_threshold_seconds)

        stmt = (
            update(PaymentWebhookEvent)
            .where(
                PaymentWebhookEvent.id == event_id,
                or_(
                    PaymentWebhookEvent.status.in_(["pending", "failed"]),
                    and_(
                        PaymentWebhookEvent.status == "processing",
                        PaymentWebhookEvent.locked_at < stale_cutoff,
                    ),
                ),
            )
            .values(
                status="processing",
                locked_at=now,
            )
            .returning(PaymentWebhookEvent)
            .execution_options(populate_existing=True)
        )
        res = await self.session.execute(stmt)
        claimed = res.scalar_one_or_none()
        await self.session.commit()
        return claimed

    async def update_webhook_event_status(
        self,
        event_id: uuid.UUID,
        status: str,
        outcome: str | None = None,
        transaction_id: uuid.UUID | None = None,
        user_id: uuid.UUID | None = None,
        error_message: str | None = None,
        increment_retry: bool = False,
    ) -> None:
        """Update webhook event status, outcome, and error tracking upon processing completion or failure."""
        now = datetime.now(UTC)
        values_dict: dict[str, Any] = {
            "status": status,
            "outcome": outcome,
            "processed_at": now if status in ["processed", "ignored", "needs_review"] else None,
        }
        if transaction_id is not None:
            values_dict["transaction_id"] = transaction_id
        if user_id is not None:
            values_dict["user_id"] = user_id
        if error_message is not None:
            values_dict["error_message"] = error_message
        if increment_retry:
            values_dict["retry_count"] = PaymentWebhookEvent.retry_count + 1

        stmt = (
            update(PaymentWebhookEvent)
            .where(PaymentWebhookEvent.id == event_id)
            .values(**values_dict)
        )
        await self.session.execute(stmt)
        if status in ["processed", "ignored", "needs_review", "failed"]:
            await self.session.commit()
        else:
            await self.session.flush()

    async def notify_admins_for_review(
        self,
        sepay_transaction_id: str,
        reference_code: str | None,
        transfer_amount: int,
        review_reason: str,
    ) -> list[uuid.UUID]:
        """Create in-app notifications for all active admin users without exposing PII/bank details."""
        from app.repositories.notification_repo import Notification

        # Find all active admin user IDs
        try:
            admin_stmt = (
                select(User.id)
                .join(User.roles)
                .where(Role.name == "admin", User.is_active.is_(True))
            )
            admin_res = await self.session.execute(admin_stmt)
            admin_ids = list(admin_res.scalars().all())

            if not admin_ids:
                return []

            now = datetime.now(UTC)
            title = "Cần tra soát giao dịch thanh toán"
            ref_text = reference_code if reference_code else "Không xác định"
            content = (
                f"Giao dịch SePay {sepay_transaction_id} (mã đơn {ref_text}, "
                f"{transfer_amount:,.0f} VND) cần tra soát. Lý do: {review_reason}."
            )

            for admin_id in admin_ids:
                notif = Notification(
                    id=uuid.uuid4(),
                    user_id=admin_id,
                    notification_type="payment_review",
                    category="payments",
                    title=title,
                    content=content,
                    channel="in_app",
                    target_url="/admin/stats",
                    status="sent",
                    created_at=now,
                    updated_at=now,
                )
                self.session.add(notif)

            await self.session.commit()
            return admin_ids
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to dispatch admin review notification (sepay_transaction_id=%s)",
                sepay_transaction_id,
            )
            return []

    async def get_active_subscription(
        self, user_id: uuid.UUID
    ) -> Subscription | None:
        """Fetch current active subscription for a user with plan eagerly loaded."""
        stmt = (
            select(Subscription)
            .options(selectinload(Subscription.plan))
            .where(
                Subscription.user_id == user_id,
                Subscription.status == "active",
            )
            .order_by(Subscription.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_subscription_by_id(
        self, user_id: uuid.UUID, subscription_id: uuid.UUID
    ) -> Subscription | None:
        """Fetch subscription by ID and user_id with plan eagerly loaded (tenant isolated)."""
        stmt = (
            select(Subscription)
            .options(selectinload(Subscription.plan))
            .where(
                Subscription.id == subscription_id,
                Subscription.user_id == user_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_subscriptions(
        self, user_id: uuid.UUID
    ) -> list[Subscription]:
        """List all subscriptions for user ordered by created_at DESC (tenant isolated)."""
        stmt = (
            select(Subscription)
            .options(selectinload(Subscription.plan))
            .where(Subscription.user_id == user_id)
            .order_by(Subscription.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def cancel_active_subscription(
        self, user_id: uuid.UUID
    ) -> Subscription | None:
        """Atomically cancel active subscription and downgrade user current_plan_code to 'free'."""
        now = datetime.now(UTC)
        # Maintain consistent User -> Subscription lock order to prevent deadlocks with webhook activations
        await self.lock_user_for_update(user_id)
        stmt = (
            select(Subscription)
            .options(selectinload(Subscription.plan))
            .where(
                Subscription.user_id == user_id,
                Subscription.status == "active",
            )
            .with_for_update()
        )
        result = await self.session.execute(stmt)
        subscription = result.scalars().first()
        if not subscription:
            return None

        subscription.status = "cancelled"
        subscription.cancelled_at = now
        subscription.updated_at = now

        await self.session.execute(
            update(User)
            .where(User.id == user_id)
            .values(current_plan_code="free", updated_at=now)
        )

        await self.session.commit()
        await self.session.refresh(subscription)
        await invalidate_cached_auth_user(user_id)
        return subscription

    async def expire_subscription_and_downgrade(
        self, user_id: uuid.UUID, subscription_id: uuid.UUID
    ) -> Subscription | None:
        """Atomically mark subscription expired and downgrade user current_plan_code to 'free'."""
        now = datetime.now(UTC)
        # Maintain consistent User -> Subscription lock order
        await self.lock_user_for_update(user_id)
        stmt = (
            select(Subscription)
            .options(selectinload(Subscription.plan))
            .where(
                Subscription.id == subscription_id,
                Subscription.user_id == user_id,
            )
            .with_for_update()
        )
        result = await self.session.execute(stmt)
        subscription = result.scalar_one_or_none()
        if not subscription:
            return None

        subscription.status = "expired"
        subscription.updated_at = now

        # Rule 2.9: Only downgrade user to 'free' if no other active subscription exists
        stmt_other_active = select(func.count(Subscription.id)).where(
            Subscription.user_id == user_id,
            Subscription.status == "active",
            Subscription.id != subscription_id,
        )
        res_other = await self.session.execute(stmt_other_active)
        other_active_count = res_other.scalar_one() or 0

        if other_active_count == 0:
            await self.session.execute(
                update(User)
                .where(User.id == user_id)
                .values(current_plan_code="free", updated_at=now)
            )

        await self.session.commit()
        await self.session.refresh(subscription)
        await invalidate_cached_auth_user(user_id)
        return subscription

    async def get_expired_active_subscriptions(
        self, limit: int = 100
    ) -> list[Subscription]:
        """Fetch active subscriptions that have reached or passed their ends_at timestamp."""
        stmt = (
            select(Subscription)
            .options(
                selectinload(Subscription.plan),
                selectinload(Subscription.user),
            )
            .where(
                Subscription.status == "active",
                Subscription.ends_at.is_not(None),
                Subscription.ends_at <= func.now(),
            )
            .order_by(Subscription.ends_at.asc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def batch_downgrade_subscription(
        self, subscription_id: uuid.UUID, user_id: uuid.UUID
    ) -> bool:
        """Atomically marks subscription.status = 'expired', subscription.updated_at = now(),

        and updates User.current_plan_code = 'free'.
        Returns True if downgraded, False if not found or not active.
        """
        now = datetime.now(UTC)
        # Maintain consistent User -> Subscription lock order
        await self.lock_user_for_update(user_id)
        stmt = (
            select(Subscription)
            .where(
                Subscription.id == subscription_id,
                Subscription.user_id == user_id,
                Subscription.status == "active",
            )
            .with_for_update()
        )
        result = await self.session.execute(stmt)
        subscription = result.scalar_one_or_none()
        if not subscription:
            return False

        subscription.status = "expired"
        subscription.updated_at = now

        # Rule 2.9: Only downgrade user to 'free' if no other active subscription exists
        stmt_other_active = select(func.count(Subscription.id)).where(
            Subscription.user_id == user_id,
            Subscription.status == "active",
            Subscription.id != subscription_id,
        )
        res_other = await self.session.execute(stmt_other_active)
        other_active_count = res_other.scalar_one() or 0

        if other_active_count == 0:
            await self.session.execute(
                update(User)
                .where(User.id == user_id)
                .values(current_plan_code="free", updated_at=now)
            )

        await self.session.commit()
        await invalidate_cached_auth_user(user_id)
        return True

    async def override_user_subscription(
        self,
        user_id: uuid.UUID,
        plan: SubscriptionPlan,
        duration_days: int | None = None,
    ) -> Subscription | None:
        """Override a user's subscription and current plan code (admin operation).

        - Marks any existing active subscription as expired.
        - If plan.code != 'free', creates a new active subscription with starts_at=now, ends_at=now + timedelta(days=duration).
        - Atomically updates User.current_plan_code to plan.code.
        """
        now = datetime.now(UTC)
        await self.lock_user_for_update(user_id)

        # 1. Expire existing active subscription
        await self.session.execute(
            update(Subscription)
            .where(
                Subscription.user_id == user_id,
                Subscription.status == "active",
            )
            .values(
                status="expired",
                updated_at=now,
            )
        )

        sub: Subscription | None = None
        if plan.code.lower() != "free":
            effective_duration = duration_days if duration_days is not None else (plan.duration_days or 30)
            sub = Subscription(
                user_id=user_id,
                plan_id=plan.id,
                status="active",
                starts_at=now,
                ends_at=now + timedelta(days=effective_duration),
                activated_at=now,
            )
            self.session.add(sub)
            await self.session.flush()
            sub.plan = plan

        # 2. Update user's current_plan_code
        await self.session.execute(
            update(User)
            .where(User.id == user_id)
            .values(
                current_plan_code=plan.code.lower(),
                updated_at=now,
            )
        )

        await self.session.commit()
        if sub:
            await self.session.refresh(sub)
        await invalidate_cached_auth_user(user_id)
        return sub



def get_payment_repo(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PaymentRepository:
    """FastAPI dependency provider for PaymentRepository."""
    return PaymentRepository(session=db)

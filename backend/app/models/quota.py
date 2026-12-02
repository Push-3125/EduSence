"""SQLAlchemy ORM models for quota domain."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.user import SubscriptionPlan, User


class QuotaPolicy(Base):
    """Plan-level quota defaults editable by Administrator without application restart."""

    __tablename__ = "quota_policies"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("subscription_plans.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    request_limit_per_day: Mapped[int] = mapped_column(Integer, nullable=False)
    token_limit_per_day: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    warning_threshold_percent: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=80
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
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

    plan: Mapped[SubscriptionPlan] = relationship("SubscriptionPlan", lazy="joined")
    updater: Mapped[User | None] = relationship(
        "User", foreign_keys=[updated_by], lazy="joined"
    )

    __table_args__ = (
        CheckConstraint(
            "request_limit_per_day >= 0",
            name="ck_quota_policies_requests",
        ),
        CheckConstraint(
            "token_limit_per_day IS NULL OR token_limit_per_day >= 0",
            name="ck_quota_policies_tokens",
        ),
        CheckConstraint(
            "warning_threshold_percent BETWEEN 1 AND 100",
            name="ck_quota_policies_warning",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<QuotaPolicy id={self.id} plan_id={self.plan_id} "
            f"requests/day={self.request_limit_per_day} tokens/day={self.token_limit_per_day} "
            f"warning={self.warning_threshold_percent}%>"
        )


class AIQuota(Base):
    """Per-user / per-period AI quota allocation and usage records representing ai_quotas table."""

    __tablename__ = "ai_quotas"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    request_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    token_limit: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    requests_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tokens_used: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    user: Mapped[User] = relationship("User", lazy="select")

    __table_args__ = (
        UniqueConstraint(
            "user_id", "period_start", "period_end", name="uq_ai_quotas_user_period"
        ),
        CheckConstraint("period_end >= period_start", name="ck_ai_quotas_period"),
        CheckConstraint(
            "(request_limit IS NULL OR request_limit >= 0) AND (token_limit IS NULL OR token_limit >= 0)",
            name="ck_ai_quotas_limits",
        ),
        CheckConstraint("requests_used >= 0 AND tokens_used >= 0", name="ck_ai_quotas_usage"),
        Index("idx_ai_quotas_period", "period_start", "period_end"),
    )


__all__ = [
    "QuotaPolicy",
    "AIQuota",
]

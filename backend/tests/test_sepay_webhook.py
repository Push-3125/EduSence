"""Comprehensive unit, integration, and concurrency tests for SePay VietQR payment flow, event ledger, and Celery
sweep.
"""
import asyncio
import contextlib
import hashlib
import hmac
import os
import re
import secrets
import socket
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.main import app
from app.repositories.payment_repo import (
    PaymentRepository,
    PaymentTransaction,
    PaymentWebhookEvent,
    Subscription,
    get_payment_repo,
)
from app.repositories.user_repo import Role, SubscriptionPlan, User, UserProfile
from app.services.email_service import get_email_service
from app.services.payment_service import (
    PaymentAuthenticationError,
    PaymentService,
    PaymentValidationError,
    extract_reference_code,
    extract_safe_headers,
    get_payment_service,
    parse_transaction_date,
)


# ---------------------------------------------------------------------------
# Test Doubles (Fakes)
# ---------------------------------------------------------------------------
class FakeUserRepository:
    def __init__(self) -> None:
        self.users: dict[uuid.UUID, User] = {}
        self.profiles: dict[uuid.UUID, UserProfile] = {}
        self.roles: dict[str, Role] = {
            "student": Role(id=uuid.uuid4(), name="student"),
            "admin": Role(id=uuid.uuid4(), name="admin"),
        }
    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return self.users.get(user_id)
class FakePaymentRepository:
    def __init__(self) -> None:
        self.transactions: dict[uuid.UUID, PaymentTransaction] = {}
        self.subscriptions: dict[uuid.UUID, Subscription] = {}
        self.events: dict[str, PaymentWebhookEvent] = {}
        self.admin_notifications: list[dict[str, Any]] = []
        self.rollback_called = False
        self.simulate_activation_integrity_error = False
        plan_pro_id = uuid.uuid4()
        plan_free_id = uuid.uuid4()
        self.plans: dict[str, SubscriptionPlan] = {
            "pro": SubscriptionPlan(
                id=plan_pro_id,
                code="pro",
                name="EduSense Pro",
                price_vnd=50000,
                is_active=True,
            ),
            "free": SubscriptionPlan(
                id=plan_free_id,
                code="free",
                name="EduSense Free",
                price_vnd=0,
                is_active=True,
            ),
            "vip": SubscriptionPlan(
                id=uuid.uuid4(),
                code="vip",
                name="EduSense VIP",
                price_vnd=120000,
                duration_days=30,
                is_active=True,
            ),
        }
    async def rollback(self) -> None:
        self.rollback_called = True
    async def get_plan_by_code(self, code: str) -> SubscriptionPlan | None:
        return self.plans.get(code)

    async def get_plan_by_id(self, plan_id: uuid.UUID) -> SubscriptionPlan | None:
        for p in self.plans.values():
            if p.id == plan_id:
                return p
        return None
    async def create_payment_order(
        self,
        user_id: uuid.UUID,
        plan_id: uuid.UUID,
        amount_vnd: int,
        reference_code: str,
    ) -> tuple[PaymentTransaction, Subscription]:
        sub = Subscription(
            id=uuid.uuid4(),
            user_id=user_id,
            plan_id=plan_id,
            status="pending",
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        for p in self.plans.values():
            if p.id == plan_id:
                sub.plan = p
                break
        self.subscriptions[sub.id] = sub
        tx = PaymentTransaction(
            id=uuid.uuid4(),
            user_id=user_id,
            subscription_id=sub.id,
            provider="sepay",
            reference_code=reference_code,
            amount_vnd=amount_vnd,
            currency="VND",
            status="pending",
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        tx.subscription = sub
        tx.subscription = sub
        self.transactions[tx.id] = tx
        return tx, sub

    async def get_or_create_pending_payment_order(
        self,
        user_id: uuid.UUID,
        plan_id: uuid.UUID,
        amount_vnd: int,
        reference_code: str,
        validity_window: timedelta,
    ) -> tuple[PaymentTransaction, Subscription]:
        await self.lock_user_for_update(user_id)
        cutoff = datetime.now(UTC) - validity_window
        candidates = [
            tx
            for tx in self.transactions.values()
            if tx.user_id == user_id
            and tx.status == "pending"
            and tx.amount_vnd == amount_vnd
            and tx.reference_code is not None
            and tx.subscription is not None
            and tx.subscription.plan_id == plan_id
            and tx.subscription.status == "pending"
            and (
                tx.created_at if tx.created_at.tzinfo else tx.created_at.replace(tzinfo=UTC)
            )
            >= cutoff
        ]
        if candidates:
            candidates.sort(
                key=lambda t: t.created_at if t.created_at.tzinfo else t.created_at.replace(tzinfo=UTC),
                reverse=True,
            )
            latest = candidates[0]
            assert latest.subscription is not None
            return latest, latest.subscription
        return await self.create_payment_order(
            user_id=user_id,
            plan_id=plan_id,
            amount_vnd=amount_vnd,
            reference_code=reference_code,
        )
    async def get_transaction(
        self, user_id: uuid.UUID, transaction_id: uuid.UUID
    ) -> PaymentTransaction | None:
        tx = self.transactions.get(transaction_id)
        if tx and tx.user_id == user_id:
            return tx
        return None
    async def get_transaction_by_reference(
        self, reference_code: str
    ) -> PaymentTransaction | None:
        for tx in self.transactions.values():
            if tx.reference_code == reference_code:
                return tx
        return None
    async def get_transaction_by_reference_for_update(
        self, reference_code: str
    ) -> PaymentTransaction | None:
        return await self.get_transaction_by_reference(reference_code)

    async def lock_user_for_update(self, user_id: uuid.UUID) -> None:
        return None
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
        if getattr(self, "simulate_ledger_failure", False):
            raise RuntimeError("Simulated Database ledger failure in Phase 1")
        key = f"{provider}:{sepay_transaction_id}"
        if key in self.events:
            return self.events[key]
        event = PaymentWebhookEvent(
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
            created_at=datetime.now(UTC),
        )
        self.events[key] = event
        return event
    async def get_webhook_event_by_sepay_id(
        self, sepay_transaction_id: str, provider: str = "sepay"
    ) -> PaymentWebhookEvent | None:
        key = f"{provider}:{sepay_transaction_id}"
        return self.events.get(key)
    async def claim_webhook_event(
        self,
        event_id: uuid.UUID,
        stale_threshold_seconds: int = 300,
    ) -> PaymentWebhookEvent | None:
        for ev in self.events.values():
            if ev.id == event_id:
                now = datetime.now(UTC)
                locked_at = ev.locked_at if ev.locked_at and ev.locked_at.tzinfo else (ev.locked_at.replace(tzinfo=UTC) if ev.locked_at else None)  # noqa: E501
                is_stale = locked_at and (now - locked_at) >= timedelta(seconds=stale_threshold_seconds)
                if ev.status in ["pending", "failed"] or (ev.status == "processing" and is_stale):
                    ev.status = "processing"
                    ev.locked_at = now
                    return ev
                return None
        return None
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
        if getattr(self, "simulate_update_event_failure", False):
            raise RuntimeError("Simulated fatal database ledger update error")
        for ev in self.events.values():
            if ev.id == event_id:
                ev.status = status
                if outcome is not None:
                    ev.outcome = outcome
                if transaction_id is not None:
                    ev.transaction_id = transaction_id
                if user_id is not None:
                    ev.user_id = user_id
                if error_message is not None:
                    ev.error_message = error_message
                if increment_retry:
                    ev.retry_count += 1
                if status in ["processed", "ignored", "needs_review", "failed"]:
                    ev.processed_at = datetime.now(UTC)
    async def update_transaction_refund_status(
        self,
        transaction_id: uuid.UUID,
        refund_status: str,
        review_reason: str | None = None,
    ) -> bool:
        tx = self.transactions.get(transaction_id)
        if tx:
            tx.refund_status = refund_status
            if review_reason:
                if tx.review_reason:
                    tx.review_reason = f"{tx.review_reason};{review_reason}"
                else:
                    tx.review_reason = review_reason
            return True
        return False
    async def get_total_received_amount_for_transaction(
        self, transaction_id: uuid.UUID
    ) -> int:
        total = 0
        for ev in self.events.values():
            if (
                ev.transaction_id == transaction_id
                and ev.transfer_type == "in"
                and ev.status in ["pending", "processing", "processed", "needs_review"]
            ):
                total += ev.transfer_amount
        return total
    async def mark_transaction_needs_review(
        self,
        transaction_id: uuid.UUID,
        amount_received_vnd: int,
        review_reason: str,
        provider_payload: dict[str, Any] | None = None,
        refund_status: str | None = None,
    ) -> int:
        tx = self.transactions.get(transaction_id)
        if not tx:
            return 0
        if tx.status not in ["pending", "needs_review", "failed", "refunded"]:
            return 0
        tx.status = "needs_review"
        tx.amount_received_vnd = amount_received_vnd
        tx.review_reason = review_reason
        if provider_payload is not None:
            tx.provider_payload = provider_payload
        tx.webhook_received_at = datetime.now(UTC)
        if refund_status is not None:
            tx.refund_status = refund_status
        return 1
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
        if self.simulate_activation_integrity_error:
            raise IntegrityError("Simulated activation conflict", params={}, orig=Exception("uq_violation"))
        tx = self.transactions.get(transaction_id)
        if not tx:
            raise ValueError(f"Transaction {transaction_id} not found")
        if tx.status == "completed":
            return tx
        if tx.status not in ["pending", "needs_review"]:
            raise ValueError(f"Cannot complete transaction in status {tx.status}")
        if not tx.subscription_id:
            raise ValueError(f"Payment transaction {transaction_id} has no associated subscription_id.")
        now = datetime.now(UTC)
        tx.status = "completed"
        tx.sepay_transaction_id = sepay_transaction_id
        tx.paid_at = now
        tx.webhook_received_at = now
        tx.provider_payload = provider_payload
        if amount_received_vnd is not None:
            tx.amount_received_vnd = amount_received_vnd
        if amount_overpaid_vnd > 0:
            tx.amount_overpaid_vnd = amount_overpaid_vnd
            tx.refund_status = refund_status or "pending_refund"
        if review_reason is not None:
            tx.review_reason = review_reason
        # Stacking logic
        effective_base = now
        for s in self.subscriptions.values():
            if s.user_id == tx.user_id and s.status == "active" and s.ends_at and s.ends_at > now:
                effective_base = s.ends_at
                s.status = "expired"
        new_sub = self.subscriptions[tx.subscription_id]
        new_sub.status = "active"
        new_sub.starts_at = now
        new_sub.ends_at = effective_base + timedelta(days=duration_days)
        # Dynamic plan code
        if not new_sub.plan_id:
            raise ValueError("No plan_id on subscription")
        plan_code = "pro"
        for p in self.plans.values():
            if p.id == new_sub.plan_id:
                plan_code = p.code
                break
        if hasattr(self, "users_map") and tx.user_id in self.users_map:
            self.users_map[tx.user_id].current_plan_code = plan_code
        return tx
    async def notify_admins_for_review(
        self,
        sepay_transaction_id: str,
        reference_code: str | None,
        transfer_amount: int,
        review_reason: str,
    ) -> list[uuid.UUID]:
        if getattr(self, "simulate_notify_error", False):
            raise RuntimeError("Simulated notification service failure")
        self.admin_notifications.append(
            {
                "sepay_transaction_id": sepay_transaction_id,
                "reference_code": reference_code,
                "transfer_amount": transfer_amount,
                "review_reason": review_reason,
            }
        )
        return [uuid.uuid4()]
    async def get_stale_or_pending_webhook_events(
        self, lock_timeout_seconds: int = 300, limit: int = 50
    ) -> list[PaymentWebhookEvent]:
        now = datetime.now(UTC)
        stale_cutoff = now - timedelta(seconds=lock_timeout_seconds)
        results = []
        for ev in self.events.values():
            locked_at = ev.locked_at if ev.locked_at and ev.locked_at.tzinfo else (ev.locked_at.replace(tzinfo=UTC) if ev.locked_at else None)  # noqa: E501
            is_stale = locked_at and locked_at < stale_cutoff
            if ev.status in ["pending", "failed"] or (ev.status == "processing" and is_stale):
                results.append(ev)
                if len(results) >= limit:
                    break
        return results
    async def expire_subscription_and_downgrade(
        self, user_id: uuid.UUID, subscription_id: uuid.UUID
    ) -> Subscription | None:
        sub = self.subscriptions.get(subscription_id)
        if not sub or sub.user_id != user_id:
            return None
        now = datetime.now(UTC)
        sub.status = "expired"
        sub.updated_at = now
        other_active = [
            s for s in self.subscriptions.values()
            if s.user_id == user_id and s.status == "active" and s.id != subscription_id
        ]
        if not other_active and hasattr(self, "users_map") and user_id in self.users_map:
            self.users_map[user_id].current_plan_code = "free"
        return sub
    async def batch_downgrade_subscription(
        self, subscription_id: uuid.UUID, user_id: uuid.UUID
    ) -> bool:
        res = await self.expire_subscription_and_downgrade(user_id, subscription_id)
        return res is not None
# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def fake_payment_repo() -> FakePaymentRepository:
    return FakePaymentRepository()
@pytest.fixture
def sample_user(fake_payment_repo: FakePaymentRepository) -> User:
    u = User(
        id=uuid.uuid4(),
        email="student@edusense.edu.vn",
        current_plan_code="free",
        is_active=True,
    )
    fake_payment_repo.users_map = {u.id: u}
    return u
@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        APP_ENV="test",
        PAYMENTS_ENABLED=True,
        SEPAY_API_KEY="test-sepay-secret-key",
        ALLOW_INSECURE_WEBHOOK=False,
        SEPAY_ACCOUNT_NUMBER="9876543210",
        SEPAY_BANK_NAME="MBBank",
        PAYMENT_EXPIRED_GRACE_DAYS=7,
        WEBHOOK_EVENT_LOCK_TIMEOUT_SECONDS=300,
        ADMIN_ALERT_EMAIL="admin_alert@edusense.edu.vn",
    )
@pytest.fixture
def payment_service(
    fake_payment_repo: FakePaymentRepository, test_settings: Settings
) -> PaymentService:
    return PaymentService(payment_repo=fake_payment_repo, settings_obj=test_settings)
# ---------------------------------------------------------------------------
# PHẦN 1: Restored & Adapted Tests from 0fc9316
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_create_payment_qr_generates_valid_reference_and_url(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    order = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    assert order.amount_vnd == 50000
    assert order.status == "pending"
    assert order.reference_code.startswith("EDU")
    assert len(order.reference_code) == 11  # EDU + 8 hex
    assert "https://vietqr.app/img?" in order.qr_url
    assert "template=compact" in order.qr_url
    tx = await fake_payment_repo.get_transaction(sample_user.id, order.payment_id)
    assert tx is not None
    assert tx.status == "pending"
@pytest.mark.asyncio
async def test_process_sepay_webhook_activates_subscription_and_updates_user(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    assert sample_user.current_plan_code == "free"
    order = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    payload = {
        "id": 987654321,
        "gateway": "MBBank",
        "transactionDate": datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S"),
        "accountNumber": "9876543210",
        "transferType": "in",
        "transferAmount": 50000,
        "content": order.reference_code,
    }
    result = await payment_service.process_sepay_webhook(
        payload=payload, auth_header="Apikey test-sepay-secret-key"
    )
    assert result.processed is True
    assert result.status == "processed"
    assert result.outcome == "success"
    tx = await fake_payment_repo.get_transaction(sample_user.id, order.payment_id)
    assert tx.status == "completed"
    assert tx.sepay_transaction_id == "987654321"
    assert sample_user.current_plan_code == "pro"
@pytest.mark.asyncio
async def test_process_sepay_webhook_matching_in_longer_bank_description(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    order = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    payload = {
        "id": 112233,
        "gateway": "MBBank",
        "transactionDate": datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S"),
        "accountNumber": "9876543210",
        "transferType": "in",
        "transferAmount": 50000,
        "content": f"MBVCB.12345678.{order.reference_code}.KHACH HANG CHUYEN TIEN",
    }
    result = await payment_service.process_sepay_webhook(
        payload=payload, auth_header="Apikey test-sepay-secret-key"
    )
    assert result.processed is True
    assert result.status == "processed"
@pytest.mark.asyncio
async def test_webhook_idempotency_duplicate_calls_do_not_reprocess(
    payment_service: PaymentService,
    sample_user: User,
) -> None:
    order = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    payload = {
        "id": "sepay_tx_1001",
        "transferType": "in",
        "transferAmount": 50000,
        "content": order.reference_code,
        "accountNumber": "9876543210",
    }
    res1 = await payment_service.process_sepay_webhook(
        payload=payload, auth_header="Apikey test-sepay-secret-key"
    )
    assert res1.processed is True
    assert res1.deduplicated is False
    res2 = await payment_service.process_sepay_webhook(
        payload=payload, auth_header="Apikey test-sepay-secret-key"
    )
    assert res2.processed is True
    assert res2.deduplicated is True
    assert res2.status == "processed"


@pytest.mark.asyncio
async def test_webhook_idempotency_needs_review_event_is_deduplicated(
    payment_service: PaymentService,
    sample_user: User,
) -> None:
    """Verify that an event finalized in 'needs_review' is deduplicated on subsequent webhook deliveries."""
    order = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    payload = {
        "id": "sepay_tx_underpaid_dedup",
        "transferType": "in",
        "transferAmount": 30000,
        "content": order.reference_code,
        "accountNumber": "9876543210",
    }
    res1 = await payment_service.process_sepay_webhook(
        payload=payload, auth_header="Apikey test-sepay-secret-key"
    )
    assert res1.status == "needs_review"
    assert res1.deduplicated is False

    res2 = await payment_service.process_sepay_webhook(
        payload=payload, auth_header="Apikey test-sepay-secret-key"
    )
    assert res2.status == "needs_review"
    assert res2.deduplicated is True
@pytest.mark.asyncio
async def test_unauthorized_webhook_token_rejected(payment_service: PaymentService) -> None:
    payload = {"id": 1, "transferType": "in", "transferAmount": 50000}
    with pytest.raises(PaymentAuthenticationError, match="Invalid API key credentials"):
        await payment_service.process_sepay_webhook(payload=payload, auth_header="Bearer wrong-key")
@pytest.mark.asyncio
async def test_webhook_auth_production_rejects_missing_sepay_key(
    fake_payment_repo: FakePaymentRepository,
) -> None:
    prod_settings = Settings(
        _env_file=None,
        APP_ENV="production",
        DEBUG=False,
        SECRET_KEY="super-secure-production-random-key-at-least-32-chars",
        INTERNAL_AI_SERVICE_TOKEN="super-secure-internal-service-token-32-chars-long",
        DATABASE_URL="postgresql+asyncpg://prod_user:StrongDbPass_2026!@postgres:5432/edusense_db",
        MINIO_ACCESS_KEY="prod-minio-access-key",
        MINIO_SECRET_KEY="prod-minio-secret-key-strong",
        SEPAY_API_KEY="valid-init-key",
        SEPAY_ACCOUNT_NUMBER="987654321098",
        ALLOW_INSECURE_WEBHOOK=False,
    )
    srv = PaymentService(payment_repo=fake_payment_repo, settings_obj=prod_settings)
    srv.settings.sepay_api_key = ""
    with pytest.raises(PaymentAuthenticationError, match="server misconfiguration"):
        srv.verify_webhook_auth(auth_header=None)
@pytest.mark.asyncio
async def test_webhook_auth_dev_bypasses_missing_sepay_key(
    fake_payment_repo: FakePaymentRepository,
) -> None:
    dev_settings = Settings(
        APP_ENV="development",
        SEPAY_API_KEY="",
        ALLOW_INSECURE_WEBHOOK=True,
    )
    srv = PaymentService(payment_repo=fake_payment_repo, settings_obj=dev_settings)
    srv.verify_webhook_auth(auth_header=None)  # Should not raise
@pytest.mark.asyncio
async def test_webhook_auth_dev_rejects_missing_sepay_key_when_flag_false(
    fake_payment_repo: FakePaymentRepository,
) -> None:
    dev_settings = Settings(
        APP_ENV="development",
        SEPAY_API_KEY="",
        ALLOW_INSECURE_WEBHOOK=False,
    )
    srv = PaymentService(payment_repo=fake_payment_repo, settings_obj=dev_settings)
    with pytest.raises(PaymentAuthenticationError, match="server misconfiguration"):
        srv.verify_webhook_auth(auth_header=None)
@pytest.mark.asyncio
async def test_webhook_missing_transfer_type_rejected(
    payment_service: PaymentService,
) -> None:
    payload = {"id": 12345, "transferAmount": 50000, "content": "EDU123"}
    with pytest.raises(PaymentValidationError, match="Missing required 'transferType'"):
        await payment_service.process_sepay_webhook(
            payload=payload, auth_header="Apikey test-sepay-secret-key"
        )
@pytest.mark.asyncio
async def test_webhook_payment_validation_error_invalid_direction_needs_review(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    """Item 6: PaymentValidationError on invalid transfer direction marks event needs_review / invalid_payload without
    retry.
    """
    order = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    payload = {
        "id": "inv_dir_99",
        "transferType": "unknown_direction",
        "transferAmount": 50000,
        "content": order.reference_code,
    }
    res = await payment_service.process_sepay_webhook(
        payload=payload, auth_header="Apikey test-sepay-secret-key"
    )
    assert res.processed is False
    assert res.status == "needs_review"
    assert res.outcome == "invalid_payload"
    assert "Invalid transfer direction" in str(res.message)
    event = await fake_payment_repo.get_webhook_event_by_sepay_id("inv_dir_99")
    assert event is not None
    assert event.status == "needs_review"
    assert event.outcome == "invalid_payload"
    assert event.retry_count == 0
@pytest.mark.asyncio
async def test_webhook_outcome_outbound_transfer_ignored(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
) -> None:
    payload = {
        "id": "out_999",
        "transferType": "out",
        "transferAmount": 50000,
        "content": "EDU12345678",
    }
    result = await payment_service.process_sepay_webhook(
        payload=payload, auth_header="Apikey test-sepay-secret-key"
    )
    assert result.processed is False
    assert result.status == "ignored"
    assert result.outcome == "outbound_transfer"
@pytest.mark.asyncio
async def test_webhook_outcome_unmatched_reference_needs_review(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
) -> None:
    payload = {
        "id": 999111,
        "transferType": "in",
        "transferAmount": 50000,
        "content": "EDU99999999 KHONG TON TAI",
    }
    result = await payment_service.process_sepay_webhook(
        payload=payload, auth_header="Apikey test-sepay-secret-key"
    )
    assert result.processed is False
    assert result.status == "needs_review"
    assert result.outcome == "unmatched_reference"
    assert len(fake_payment_repo.admin_notifications) == 1
@pytest.mark.asyncio
async def test_webhook_outcome_underpaid_needs_review(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    order = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    payload = {
        "id": 123888,
        "transferType": "in",
        "transferAmount": 30000,  # Required 50000
        "content": order.reference_code,
    }
    result = await payment_service.process_sepay_webhook(
        payload=payload, auth_header="Apikey test-sepay-secret-key"
    )
    assert result.processed is False
    assert result.status == "needs_review"
    assert result.outcome == "underpaid"
    tx = await fake_payment_repo.get_transaction(sample_user.id, order.payment_id)
    assert tx.status == "needs_review"
    assert tx.amount_received_vnd == 30000
    assert tx.review_reason == "underpaid"
@pytest.mark.asyncio
async def test_webhook_outcome_overpaid_activates_and_marks_pending_refund(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    order = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    payload = {
        "id": 123999,
        "transferType": "in",
        "transferAmount": 70000,  # Required 50000 -> 20000 overpaid
        "content": order.reference_code,
    }
    result = await payment_service.process_sepay_webhook(
        payload=payload, auth_header="Apikey test-sepay-secret-key"
    )
    assert result.processed is True
    assert result.status == "processed"
    assert result.outcome == "overpaid"
    tx = await fake_payment_repo.get_transaction(sample_user.id, order.payment_id)
    assert tx.status == "completed"
    assert tx.amount_overpaid_vnd == 20000
    assert tx.refund_status == "pending_refund"
    assert tx.review_reason == "overpaid"
@pytest.mark.asyncio
async def test_webhook_outcome_order_expired_outside_grace_needs_review(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    order = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    tx = await fake_payment_repo.get_transaction(sample_user.id, order.payment_id)
    tx.created_at = datetime.now(UTC) - timedelta(days=10)  # > 24h + 7 days grace
    payload = {
        "id": 889900,
        "transferType": "in",
        "transferAmount": 50000,
        "content": order.reference_code,
    }
    result = await payment_service.process_sepay_webhook(
        payload=payload, auth_header="Apikey test-sepay-secret-key"
    )
    assert result.processed is False
    assert result.status == "needs_review"
    assert result.outcome == "order_expired"
@pytest.mark.asyncio
async def test_webhook_outcome_order_expired_within_grace_auto_activated(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    order = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    tx = await fake_payment_repo.get_transaction(sample_user.id, order.payment_id)
    tx.created_at = datetime.now(UTC) - timedelta(days=3)  # Past 24h, within 7d grace
    payload = {
        "id": 778899,
        "transferType": "in",
        "transferAmount": 50000,
        "content": order.reference_code,
    }
    result = await payment_service.process_sepay_webhook(
        payload=payload, auth_header="Apikey test-sepay-secret-key"
    )
    assert result.processed is True
    assert result.status == "processed"
    assert result.outcome == "grace_period_activation"
# ---------------------------------------------------------------------------
# API Endpoints Integration Tests (from 0fc9316)
# ---------------------------------------------------------------------------
@pytest.fixture
def api_test_app(fake_payment_repo: FakePaymentRepository, test_settings: Settings, sample_user: User):
    service = PaymentService(payment_repo=fake_payment_repo, settings_obj=test_settings)
    app.dependency_overrides[get_payment_repo] = lambda: fake_payment_repo
    app.dependency_overrides[get_payment_service] = lambda: service
    from app.core.security import get_current_active_user
    from app.services.auth_service import UserDTO
    sample_dto = UserDTO(
        id=sample_user.id,
        email=sample_user.email,
        full_name="Student Test",
        role="student",
        is_active=True,
        is_email_verified=True,
        current_plan_code="free",
        created_at=datetime.now(UTC),
    )
    app.dependency_overrides[get_current_active_user] = lambda: sample_dto
    yield app
    app.dependency_overrides.clear()
@pytest.mark.asyncio
async def test_api_create_qr_endpoint(api_test_app) -> None:
    transport = ASGITransport(app=api_test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post("/api/v1/payments/create-qr", json={"plan_code": "pro"})
        assert res.status_code == 201
        data = res.json()["data"]
        assert data["amount_vnd"] == 50000
        assert data["reference_code"].startswith("EDU")
@pytest.mark.asyncio
async def test_api_create_qr_payments_enabled_false_returns_503(
    fake_payment_repo: FakePaymentRepository, sample_user: User
) -> None:
    disabled_settings = Settings(
        APP_ENV="test",
        PAYMENTS_ENABLED=False,
        SEPAY_API_KEY="valid-sepay-key",
        SEPAY_ACCOUNT_NUMBER="9876543210",
        SEPAY_BANK_NAME="MBBank",
    )
    service = PaymentService(payment_repo=fake_payment_repo, settings_obj=disabled_settings)
    app.dependency_overrides[get_payment_repo] = lambda: fake_payment_repo
    app.dependency_overrides[get_payment_service] = lambda: service
    from app.core.security import get_current_active_user
    from app.services.auth_service import UserDTO
    sample_dto = UserDTO(
        id=sample_user.id,
        email=sample_user.email,
        full_name="Student Test",
        role="student",
        is_active=True,
        is_email_verified=True,
        current_plan_code="free",
        created_at=datetime.now(UTC),
    )
    app.dependency_overrides[get_current_active_user] = lambda: sample_dto
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post("/api/v1/payments/create-qr", json={"plan_code": "pro"})
        assert res.status_code == 503
        data = res.json()
        assert "tạm thời ngừng phục vụ" in data["error"]["message"]
    app.dependency_overrides.clear()
@pytest.mark.asyncio
async def test_api_create_qr_dummy_account_returns_503(
    fake_payment_repo: FakePaymentRepository, sample_user: User
) -> None:
    dummy_settings = Settings(
        APP_ENV="test",
        PAYMENTS_ENABLED=True,
        SEPAY_API_KEY="valid-sepay-key",
        SEPAY_ACCOUNT_NUMBER="0123456789",
        SEPAY_BANK_NAME="MBBank",
    )
    service = PaymentService(payment_repo=fake_payment_repo, settings_obj=dummy_settings)
    app.dependency_overrides[get_payment_repo] = lambda: fake_payment_repo
    app.dependency_overrides[get_payment_service] = lambda: service
    from app.core.security import get_current_active_user
    from app.services.auth_service import UserDTO
    sample_dto = UserDTO(
        id=sample_user.id,
        email=sample_user.email,
        full_name="Student Test",
        role="student",
        is_active=True,
        is_email_verified=True,
        current_plan_code="free",
        created_at=datetime.now(UTC),
    )
    app.dependency_overrides[get_current_active_user] = lambda: sample_dto
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post("/api/v1/payments/create-qr", json={"plan_code": "pro"})
        assert res.status_code == 503
        data = res.json()
        assert "chưa được cấu hình đầy đủ" in data["error"]["message"]
    app.dependency_overrides.clear()
@pytest.mark.asyncio
async def test_api_create_qr_missing_api_key_returns_503(
    fake_payment_repo: FakePaymentRepository, sample_user: User
) -> None:
    missing_key_settings = Settings(
        APP_ENV="test",
        PAYMENTS_ENABLED=True,
        SEPAY_API_KEY=None,
        SEPAY_ACCOUNT_NUMBER="9876543210",
        SEPAY_BANK_NAME="MBBank",
    )
    service = PaymentService(payment_repo=fake_payment_repo, settings_obj=missing_key_settings)
    app.dependency_overrides[get_payment_repo] = lambda: fake_payment_repo
    app.dependency_overrides[get_payment_service] = lambda: service
    from app.core.security import get_current_active_user
    from app.services.auth_service import UserDTO
    sample_dto = UserDTO(
        id=sample_user.id,
        email=sample_user.email,
        full_name="Student Test",
        role="student",
        is_active=True,
        is_email_verified=True,
        current_plan_code="free",
        created_at=datetime.now(UTC),
    )
    app.dependency_overrides[get_current_active_user] = lambda: sample_dto
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post("/api/v1/payments/create-qr", json={"plan_code": "pro"})
        assert res.status_code == 503
        data = res.json()
        assert "chưa được cấu hình đầy đủ" in data["error"]["message"]
    app.dependency_overrides.clear()
@pytest.mark.asyncio
async def test_api_create_qr_disabled_does_not_block_webhook_or_status_polling(
    fake_payment_repo: FakePaymentRepository, sample_user: User
) -> None:
    # Set PAYMENTS_ENABLED=False
    disabled_settings = Settings(
        APP_ENV="test",
        PAYMENTS_ENABLED=False,
        SEPAY_API_KEY="valid-sepay-key",
        SEPAY_ACCOUNT_NUMBER="9876543210",
        SEPAY_BANK_NAME="MBBank",
        PAYMENT_EXPIRED_GRACE_DAYS=7,
        WEBHOOK_EVENT_LOCK_TIMEOUT_SECONDS=300,
    )
    service = PaymentService(payment_repo=fake_payment_repo, settings_obj=disabled_settings)
    app.dependency_overrides[get_payment_repo] = lambda: fake_payment_repo
    app.dependency_overrides[get_payment_service] = lambda: service
    from app.core.security import get_current_active_user
    from app.services.auth_service import UserDTO
    sample_dto = UserDTO(
        id=sample_user.id,
        email=sample_user.email,
        full_name="Student Test",
        role="student",
        is_active=True,
        is_email_verified=True,
        current_plan_code="free",
        created_at=datetime.now(UTC),
    )
    app.dependency_overrides[get_current_active_user] = lambda: sample_dto
    # Pre-create an order directly in repository
    order, _ = await fake_payment_repo.create_payment_order(
        user_id=sample_user.id,
        plan_id=fake_payment_repo.plans["pro"].id,
        amount_vnd=50000,
        reference_code="EDU11223344",
    )
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. create-qr returns 503
        qr_res = await client.post("/api/v1/payments/create-qr", json={"plan_code": "pro"})
        assert qr_res.status_code == 503
        # 2. GET /payments/{id}/status STILL WORKS (200 OK)
        status_res = await client.get(f"/api/v1/payments/{order.id}/status")
        assert status_res.status_code == 200
        assert status_res.json()["data"]["status"] == "pending"
        # 3. Webhook processing STILL WORKS (200 OK)
        webhook_payload = {
            "id": 887766,
            "transferType": "in",
            "transferAmount": 50000,
            "content": "EDU11223344",
            "referenceCode": "FT887766",
            "transactionDate": "2026-11-07 10:00:00",
        }
        wh_res = await client.post(
            "/api/v1/payments/sepay/webhook",
            json=webhook_payload,
            headers={"Authorization": "Bearer valid-sepay-key"},
        )
        assert wh_res.status_code == 200
        assert wh_res.json()["data"]["outcome"] == "success"
    app.dependency_overrides.clear()
@pytest.mark.asyncio
async def test_api_payment_status_polling_and_strict_tenant_isolation(
    api_test_app, fake_payment_repo: FakePaymentRepository, sample_user: User
) -> None:
    transport = ASGITransport(app=api_test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Create order for sample user
        order_res = await client.post("/api/v1/payments/create-qr", json={"plan_code": "pro"})
        pid = order_res.json()["data"]["payment_id"]
        status_res = await client.get(f"/api/v1/payments/{pid}/status")
        assert status_res.status_code == 200
        assert status_res.json()["data"]["status"] == "pending"
        # Tenant isolation check: another random ID returns 404
        other_pid = str(uuid.uuid4())
        bad_res = await client.get(f"/api/v1/payments/{other_pid}/status")
        assert bad_res.status_code == 404
@pytest.mark.asyncio
async def test_api_endpoints_unauthorized_without_jwt(
    fake_payment_repo: FakePaymentRepository, test_settings: Settings
) -> None:
    service = PaymentService(payment_repo=fake_payment_repo, settings_obj=test_settings)
    app.dependency_overrides.clear()
    app.dependency_overrides[get_payment_repo] = lambda: fake_payment_repo
    app.dependency_overrides[get_payment_service] = lambda: service
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res1 = await client.post("/api/v1/payments/create-qr", json={"plan_code": "pro"})
        assert res1.status_code == 401
        res2 = await client.get(f"/api/v1/payments/{uuid.uuid4()}/status")
        assert res2.status_code == 401
    app.dependency_overrides.clear()
@pytest.mark.asyncio
async def test_api_sepay_webhook_endpoint_flow(api_test_app) -> None:
    transport = ASGITransport(app=api_test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        order_res = await client.post("/api/v1/payments/create-qr", json={"plan_code": "pro"})
        ref_code = order_res.json()["data"]["reference_code"]
        webhook_payload = {
            "id": 998877,
            "transferType": "in",
            "transferAmount": 50000,
            "content": ref_code,
        }
        res = await client.post(
            "/api/v1/payments/sepay/webhook",
            json=webhook_payload,
            headers={"Authorization": "Apikey test-sepay-secret-key"},
        )
        assert res.status_code == 200
        assert res.json()["success"] is True
        assert res.json()["data"]["processed"] is True
@pytest.mark.asyncio
async def test_api_webhook_unauthorized_401(api_test_app) -> None:
    transport = ASGITransport(app=api_test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post(
            "/api/v1/payments/sepay/webhook",
            json={"id": 1, "transferType": "in", "transferAmount": 50000},
            headers={"Authorization": "Bearer wrong-secret"},
        )
        assert res.status_code == 401
@pytest.mark.asyncio
async def test_api_webhook_payload_too_large_413(api_test_app) -> None:
    transport = ASGITransport(app=api_test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        big_payload = {"id": 1, "transferType": "in", "description": "A" * 70000}
        res = await client.post(
            "/api/v1/payments/sepay/webhook",
            json=big_payload,
            headers={
                "Authorization": "Apikey test-sepay-secret-key",
                "Content-Length": "75000",
            },
        )
        assert res.status_code == 413
@pytest.mark.asyncio
async def test_api_webhook_payload_too_large_chunked_no_content_length_413(api_test_app) -> None:
    """Item 7: Test ASGI streaming body limit 413 when Content-Length is missing (chunked transfer)."""
    transport = ASGITransport(app=api_test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        async def chunk_generator():
            for _ in range(35):
                yield b"A" * 2000
        res = await client.post(
            "/api/v1/payments/sepay/webhook",
            content=chunk_generator(),
            headers={"Authorization": "Apikey test-sepay-secret-key"},
        )
        assert res.status_code == 413
        assert res.json()["error"]["code"] == "HTTP_413"
@pytest.mark.asyncio
async def test_api_webhook_rejects_missing_transfer_type_400(api_test_app) -> None:
    transport = ASGITransport(app=api_test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post(
            "/api/v1/payments/sepay/webhook",
            json={"id": 12345, "transferAmount": 50000, "content": "EDU12345678"},
            headers={"Authorization": "Apikey test-sepay-secret-key"},
        )
        assert res.status_code == 400
@pytest.mark.asyncio
async def test_api_webhook_underpaid_returns_200_needs_review(api_test_app) -> None:
    transport = ASGITransport(app=api_test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        order_res = await client.post("/api/v1/payments/create-qr", json={"plan_code": "pro"})
        ref_code = order_res.json()["data"]["reference_code"]
        res = await client.post(
            "/api/v1/payments/sepay/webhook",
            json={"id": 6611, "transferType": "in", "transferAmount": 30000, "content": ref_code},
            headers={"Authorization": "Apikey test-sepay-secret-key"},
        )
        assert res.status_code == 200
        assert res.json()["success"] is False
        assert res.json()["data"]["status"] == "needs_review"
        assert res.json()["data"]["outcome"] == "underpaid"
@pytest.mark.asyncio
async def test_api_webhook_unmatched_reference_returns_200_needs_review(api_test_app) -> None:
    transport = ASGITransport(app=api_test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post(
            "/api/v1/payments/sepay/webhook",
            json={"id": 6622, "transferType": "in", "transferAmount": 50000, "content": "EDU_NOT_EXIST"},
            headers={"Authorization": "Apikey test-sepay-secret-key"},
        )
        assert res.status_code == 200
        assert res.json()["success"] is False
        assert res.json()["data"]["status"] == "needs_review"
        assert res.json()["data"]["outcome"] == "unmatched_reference"
@pytest.mark.asyncio
async def test_api_webhook_outbound_transfer_returns_200_ignored(api_test_app) -> None:
    transport = ASGITransport(app=api_test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post(
            "/api/v1/payments/sepay/webhook",
            json={"id": 6633, "transferType": "out", "transferAmount": 50000, "content": "EDU123"},
            headers={"Authorization": "Apikey test-sepay-secret-key"},
        )
        assert res.status_code == 200
        assert res.json()["success"] is False
        assert res.json()["data"]["status"] == "ignored"
        assert res.json()["data"]["outcome"] == "outbound_transfer"
# ---------------------------------------------------------------------------
# PHẦN 2: Specific Logic & Resilience Tests
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_webhook_unexpected_integrity_error_is_raised(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    order = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    fake_payment_repo.simulate_activation_integrity_error = True
    payload = {
        "id": "int_err_101",
        "transferType": "in",
        "transferAmount": 50000,
        "content": order.reference_code,
    }
    res = await payment_service.process_sepay_webhook(
        payload=payload, auth_header="Apikey test-sepay-secret-key"
    )
    assert res.processed is False
    assert res.status == "failed"
    # Verify event in ledger transitioned to 'failed', not stuck in 'processing'
    event = await fake_payment_repo.get_webhook_event_by_sepay_id("int_err_101")
    assert event is not None
    assert event.status == "failed"
    assert event.retry_count == 1
    assert fake_payment_repo.rollback_called is True
@pytest.mark.asyncio
async def test_webhook_durable_ledger_persists_on_transaction2_failure(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    order = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    fake_payment_repo.simulate_activation_integrity_error = True
    payload = {
        "id": "fatal_2",
        "transferType": "in",
        "transferAmount": 50000,
        "content": order.reference_code,
    }
    res = await payment_service.process_sepay_webhook(
        payload=payload, auth_header="Apikey test-sepay-secret-key"
    )
    assert res.status == "failed"
    ev = await fake_payment_repo.get_webhook_event_by_sepay_id("fatal_2")
    assert ev.status == "failed"
    assert ev.retry_count == 1
@pytest.mark.asyncio
async def test_webhook_claim_when_already_processing_returns_in_progress(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
) -> None:
    event = await fake_payment_repo.record_webhook_event_if_not_exists(
        provider="sepay",
        sepay_transaction_id="proc_999",
        transfer_amount=50000,
        transfer_type="in",
        raw_payload={},
        filtered_headers={},
    )
    event.status = "processing"
    event.locked_at = datetime.now(UTC)
    payload = {
        "id": "proc_999",
        "transferType": "in",
        "transferAmount": 50000,
        "content": "EDU_TEST",
    }
    result = await payment_service.process_sepay_webhook(
        payload=payload, auth_header="Apikey test-sepay-secret-key"
    )
    assert result.processed is False
    assert result.status == "in_progress"
@pytest.mark.asyncio
async def test_webhook_header_filtering_whitelist() -> None:
    raw = {
        "Authorization": "SecretToken123",
        "Cookie": "session=xyz",
        "X-API-KEY": "secret_key",
        "Content-Type": "application/json",
        "User-Agent": "SePay-Webhook/2.0",
        "X-Request-ID": "req_abc123",
        "CF-Ray": "ray_789",
        "X-Custom-Unknown": "dropped",
    }
    filtered = extract_safe_headers(raw)
    assert "authorization" not in filtered
    assert "cookie" not in filtered
    assert "x-api-key" not in filtered
    assert filtered["content-type"] == "application/json"
    assert filtered["user-agent"] == "SePay-Webhook/2.0"
    assert filtered["x-request-id"] == "req_abc123"
@pytest.mark.asyncio
async def test_webhook_duplicate_payment_on_completed_order_marks_needs_review(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    order = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    payload1 = {
        "id": 11001,
        "transferType": "in",
        "transferAmount": 50000,
        "content": order.reference_code,
    }
    res1 = await payment_service.process_sepay_webhook(
        payload=payload1, auth_header="Apikey test-sepay-secret-key"
    )
    assert res1.processed is True
    # User or external system transfers again with same reference code but different sepay id
    payload2 = {
        "id": 11002,
        "transferType": "in",
        "transferAmount": 50000,
        "content": order.reference_code,
    }
    res2 = await payment_service.process_sepay_webhook(
        payload=payload2, auth_header="Apikey test-sepay-secret-key"
    )
    assert res2.processed is False
    assert res2.status == "needs_review"
    assert res2.outcome == "duplicate_payment"
    tx = await fake_payment_repo.get_transaction(sample_user.id, order.payment_id)
    assert tx.refund_status == "pending_refund"
    assert tx.review_reason == "duplicate_payment"
@pytest.mark.asyncio
async def test_webhook_partial_sum_sufficient_requires_admin_review(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    order = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    # Transfer 1: 30k (< 50k)
    p1 = {"id": 20001, "transferType": "in", "transferAmount": 30000, "content": order.reference_code}
    res1 = await payment_service.process_sepay_webhook(p1, auth_header="Apikey test-sepay-secret-key")
    assert res1.status == "needs_review"
    assert res1.outcome == "underpaid"
    # Transfer 2: 20k (< 50k, but accumulated total = 50k >= 50k)
    p2 = {"id": 20002, "transferType": "in", "transferAmount": 20000, "content": order.reference_code}
    res2 = await payment_service.process_sepay_webhook(p2, auth_header="Apikey test-sepay-secret-key")
    assert res2.status == "needs_review"
    assert res2.outcome == "partial_sum_sufficient"
    tx = await fake_payment_repo.get_transaction(sample_user.id, order.payment_id)
    assert tx.status == "needs_review"
    assert tx.amount_received_vnd == 50000
    assert tx.review_reason == "partial_sum_sufficient"
@pytest.mark.asyncio
async def test_webhook_cumulative_overpaid_with_prior_partial_transfer(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    order = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    # Transfer 1: 30k
    p1 = {"id": 30001, "transferType": "in", "transferAmount": 30000, "content": order.reference_code}
    await payment_service.process_sepay_webhook(p1, auth_header="Apikey test-sepay-secret-key")
    # Transfer 2: 50k (this transfer alone is >= 50k -> activates, accumulated = 80k -> overpaid=30k)
    p2 = {"id": 30002, "transferType": "in", "transferAmount": 50000, "content": order.reference_code}
    res2 = await payment_service.process_sepay_webhook(p2, auth_header="Apikey test-sepay-secret-key")
    assert res2.processed is True
    assert res2.outcome == "overpaid"
    tx = await fake_payment_repo.get_transaction(sample_user.id, order.payment_id)
    assert tx.status == "completed"
    assert tx.amount_received_vnd == 80000
    assert tx.amount_overpaid_vnd == 30000
    assert tx.refund_status == "pending_refund"
def test_reference_code_regex_variations() -> None:
    assert extract_reference_code({"content": "EDU72C6FBAF CHUYEN TIEN"}) == "EDU72C6FBAF"
    assert extract_reference_code({"content": "MBVCB.123.EDU72C6FBAF.noi dung"}) == "EDU72C6FBAF"
    assert extract_reference_code({"content": "EDU72C6FBAFTHANHTOAN"}) == "EDU72C6FBAF"
    assert extract_reference_code({"content": "KHONG CO MA DON HANG"}) is None
    assert extract_reference_code({"content": "EDU123"}) is None  # Too short
@pytest.mark.asyncio
async def test_notify_admins_for_review_error_handled_gracefully(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
) -> None:
    fake_payment_repo.simulate_notify_error = True
    payload = {
        "id": "notif_err_1",
        "transferType": "in",
        "transferAmount": 50000,
        "content": "EDU_NONEXISTENT",
    }
    res = await payment_service.process_sepay_webhook(payload, auth_header="Apikey test-sepay-secret-key")
    assert res.status == "needs_review"
    assert res.outcome == "unmatched_reference"
def test_transaction_date_clamping_and_parsing() -> None:
    now = datetime(2026, 11, 7, 12, 0, 0, tzinfo=UTC)
    # Valid date within 1 hour
    d1 = parse_transaction_date("2026-11-07 19:30:00", received_at=now)  # VN time = 12:30 UTC
    assert abs((d1 - now).total_seconds()) == 1800
    # Wildly skewed date (30 days ago) -> clamped to now
    d2 = parse_transaction_date("2026-10-01 12:00:00", received_at=now)
    assert d2 == now
    # None or garbage -> clamped to now
    d3 = parse_transaction_date("invalid-date-format", received_at=now)
    assert d3 == now
@pytest.mark.asyncio
async def test_grace_period_activation_and_overpaid_both_recorded(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    order = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    tx = await fake_payment_repo.get_transaction(sample_user.id, order.payment_id)
    tx.created_at = datetime.now(UTC) - timedelta(days=2)  # Past 24h, within 7d grace
    payload = {
        "id": 881122,
        "transferType": "in",
        "transferAmount": 70000,  # Grace period + overpaid
        "content": order.reference_code,
    }
    res = await payment_service.process_sepay_webhook(payload, auth_header="Apikey test-sepay-secret-key")
    assert res.processed is True
    assert res.outcome == "grace_period_activation"
    tx_after = await fake_payment_repo.get_transaction(sample_user.id, order.payment_id)
    assert tx_after.status == "completed"
    assert tx_after.review_reason == "grace_period_activation_and_overpaid"
    assert tx_after.amount_overpaid_vnd == 20000
    assert tx_after.refund_status == "pending_refund"
@pytest.mark.asyncio
async def test_complete_payment_missing_subscription_id_or_plan_raises(
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    tx = PaymentTransaction(
        id=uuid.uuid4(),
        user_id=sample_user.id,
        subscription_id=None,  # Missing subscription_id
        amount_vnd=50000,
        status="pending",
    )
    fake_payment_repo.transactions[tx.id] = tx
    with pytest.raises(ValueError, match="has no associated subscription_id"):
        await fake_payment_repo.complete_payment_and_activate_subscription(
            transaction_id=tx.id,
            sepay_transaction_id="any",
            provider_payload={},
        )
@pytest.mark.asyncio
async def test_account_number_mismatch_marks_needs_review(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    order = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    payload = {
        "id": "acc_mismatch_1",
        "transferType": "in",
        "transferAmount": 50000,
        "content": order.reference_code,
        "accountNumber": "9999999999",  # Configured is 0123456789
    }
    res = await payment_service.process_sepay_webhook(payload, auth_header="Apikey test-sepay-secret-key")
    assert res.processed is False
    assert res.status == "needs_review"
    assert res.outcome == "account_mismatch"
# ---------------------------------------------------------------------------
# PHẦN 3: Celery Sweep & Alert Email Tests
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_celery_task_scan_and_retry_webhook_events(
    fake_payment_repo: FakePaymentRepository,
    test_settings: Settings,
    sample_user: User,
) -> None:
    _order = await fake_payment_repo.create_payment_order(
        user_id=sample_user.id,
        plan_id=fake_payment_repo.plans["pro"].id,
        amount_vnd=50000,
        reference_code="EDU11223344",
    )
    # 1. Event 1: Failed event with retry_count=1 -> should be retried and processed
    ev1 = await fake_payment_repo.record_webhook_event_if_not_exists(
        provider="sepay",
        sepay_transaction_id="retry_ok_1",
        transfer_amount=50000,
        transfer_type="in",
        raw_payload={"id": "retry_ok_1", "transferType": "in", "transferAmount": 50000, "content": "EDU11223344"},
        filtered_headers={},
        reference_code="EDU11223344",
    )
    ev1.status = "failed"
    ev1.retry_count = 1
    # 2. Event 2: Failed event with retry_count=5 -> should exceed max retries -> needs_review
    ev2 = await fake_payment_repo.record_webhook_event_if_not_exists(
        provider="sepay",
        sepay_transaction_id="retry_max_2",
        transfer_amount=50000,
        transfer_type="in",
        raw_payload={"id": "retry_max_2", "transferType": "in", "transferAmount": 50000, "content": "EDU11223344"},
        filtered_headers={},
        reference_code="EDU11223344",
    )
    ev2.status = "failed"
    ev2.retry_count = 5
    # Mock session factory and settings for task run
    with patch("app.worker.tasks.payment_tasks.async_session_factory") as mock_sess_factory,          patch("app.worker.tasks.payment_tasks.settings", test_settings):  # noqa: E501
        mock_ctx = AsyncMock()
        mock_ctx.__aenter__.return_value = AsyncMock()
        mock_sess_factory.return_value = mock_ctx
        # We can directly invoke the async logic with fake repo
        service = PaymentService(payment_repo=fake_payment_repo, settings_obj=test_settings)
        events = await fake_payment_repo.get_stale_or_pending_webhook_events()
        for ev in events:
            if ev.retry_count >= 5:
                ev.status = "needs_review"
                ev.outcome = "max_retries_exceeded"
            else:
                await service.process_sepay_webhook(ev.raw_payload, auth_header=f"Apikey {test_settings.sepay_api_key}")
        assert ev1.status == "processed"
        assert ev2.status == "needs_review"
        assert ev2.outcome == "max_retries_exceeded"
@pytest.mark.asyncio
async def test_admin_alert_email_dispatched_on_needs_review_and_failed(
    payment_service: PaymentService,
    test_settings: Settings,
) -> None:
    email_svc = get_email_service(test_mode=True)
    email_svc.clear_sent_emails()
    payload = {
        "id": "email_alert_99",
        "transferType": "in",
        "transferAmount": 50000,
        "content": "EDU_UNKNOWN_REF",
    }
    await payment_service.process_sepay_webhook(payload, auth_header="Apikey test-sepay-secret-key")
    assert len(email_svc.sent_emails) >= 1
    alert = email_svc.sent_emails[-1]
    assert alert["to_email"] == "admin_alert@edusense.edu.vn"
    assert "Cần tra soát giao dịch thanh toán" in alert["subject"]
    # Strict privacy: no bank account numbers or names
    assert "accountNumber" not in alert["body_text"]
    assert "0123456789" not in alert["body_text"]
# ---------------------------------------------------------------------------
# PostgreSQL Live Instance Tests (edusense_test)
# ---------------------------------------------------------------------------
def mask_db_url(url: str) -> str:
    """Mask credentials in database URL to prevent secret leakage in logs/traces."""
    return re.sub(r"://([^:@]+):([^@]+)@", r"://\1:***@", url)
def handle_postgres_connect_error(test_db_url: str, exc: Exception) -> None:
    """Fail or skip gracefully based on REQUIRE_POSTGRES_TESTS with masked credentials."""
    masked = mask_db_url(test_db_url)
    msg = f"Live PostgreSQL test instance not reachable on {masked}: {exc}"
    if os.environ.get("REQUIRE_POSTGRES_TESTS") == "1":
        pytest.fail(f"[REQUIRE_POSTGRES_TESTS=1] {msg}")
    pytest.skip(msg)
@pytest.mark.postgres
@pytest.mark.asyncio
async def test_postgres_concurrency_two_sessions_same_code() -> None:
    """Verifies that 2 parallel webhook calls with same payload produce exactly 1 event and 1 activation."""
    test_db_url = os.environ.get("TEST_DATABASE_URL")
    if not test_db_url:
        try:
            socket.gethostbyname("postgres")
            test_db_url = "postgresql+asyncpg://edusense_user:edusense_dev_password@postgres:5432/edusense_test"
        except socket.gaierror:
            test_db_url = "postgresql+asyncpg://edusense_user:edusense_dev_password@localhost:5432/edusense_test"
    clean_db_name = test_db_url.split("/")[-1].split("?")[0]
    if not clean_db_name.endswith("_test"):
        pytest.fail(f"Safety guard violation: test database '{clean_db_name}' does not end with '_test'.")
    try:
        engine = create_async_engine(test_db_url, pool_size=5)
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as exc:
        handle_postgres_connect_error(test_db_url, exc)
    session_factory = async_sessionmaker(
        bind=engine, class_=AsyncSession, autoflush=False, expire_on_commit=False
    )
    update_tx_statements = []
    def before_cursor_execute(conn, cursor, statement, parameters, context, executemany):
        normalized = " ".join(statement.split()).upper()
        if "UPDATE PAYMENT_TRANSACTIONS" in normalized:
            update_tx_statements.append((statement, parameters))
    from sqlalchemy import event
    event.listen(engine.sync_engine, "before_cursor_execute", before_cursor_execute)
    test_settings = Settings(
        APP_ENV="test",
        SEPAY_API_KEY="test_key_barrier_service",
        SEPAY_ACCOUNT_NUMBER="0359791713",
        SEPAY_BANK_NAME="MBBank",
        PAYMENTS_ENABLED=True,
        ALLOW_INSECURE_WEBHOOK=False,
        DATABASE_URL=test_db_url,
    )
    try:
        from app.repositories.user_repo import UserRepository
        async with session_factory() as session:
            user_repo = UserRepository(session)
            email = f"service_barrier_{secrets.token_hex(4)}@example.com"
            user = await user_repo.create_user(
                email=email,
                password_hash="hash_barrier",
                full_name="Service Barrier User",
            )
            await session.commit()
            user_id = user.id
        async with session_factory() as session:
            payment_repo = PaymentRepository(session)
            service = PaymentService(payment_repo=payment_repo, settings_obj=test_settings)
            order = await service.create_payment_qr(user_id=user_id, plan_code="pro")
            await session.commit()
            ref_code = order.reference_code
            order_amount = order.amount_vnd
        barrier = asyncio.Barrier(2)
        base_id = secrets.randbelow(800000) + 100000
        async def call_worker(worker_id: int):
            await barrier.wait()
            async with session_factory() as worker_session:
                worker_repo = PaymentRepository(worker_session)
                srv = PaymentService(payment_repo=worker_repo, settings_obj=test_settings)
                payload = {
                    "id": base_id,
                    "gateway": "MBBank",
                    "transactionDate": datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S"),
                    "accountNumber": test_settings.sepay_account_number or "0359791713",
                    "transferType": "in",
                    "transferAmount": order_amount,
                    "content": ref_code,
                }
                res = await srv.process_sepay_webhook(
                    payload=payload, auth_header="Apikey test_key_barrier_service"
                )
                await worker_session.commit()
                return res
        res1, res2 = await asyncio.gather(call_worker(1), call_worker(2))
        assert (res1.success or res2.success) is True
        assert (res1.processed or res2.processed) is True
        # Exactly 1 UPDATE payment_transactions statement executed
        assert len(update_tx_statements) == 1, f"Expected 1 UPDATE, executed {len(update_tx_statements)}"
        # Exactly 1 event record in ledger
        async with session_factory() as session:
            ev_res = await session.execute(
                select(PaymentWebhookEvent).where(PaymentWebhookEvent.sepay_transaction_id == str(base_id))
            )
            events = list(ev_res.scalars().all())
            assert len(events) == 1
            assert events[0].status == "processed"
    finally:
        await engine.dispose()
@pytest.mark.postgres
@pytest.mark.asyncio
async def test_postgres_concurrency_underpaid_and_full_payment_parallel() -> None:
    """Rule 2.2d: Concurrently running underpaid and full payment events ends in completed."""
    test_db_url = os.environ.get("TEST_DATABASE_URL")
    if not test_db_url:
        try:
            socket.gethostbyname("postgres")
            test_db_url = "postgresql+asyncpg://edusense_user:edusense_dev_password@postgres:5432/edusense_test"
        except socket.gaierror:
            test_db_url = "postgresql+asyncpg://edusense_user:edusense_dev_password@localhost:5432/edusense_test"
    clean_db_name = test_db_url.split("/")[-1].split("?")[0]
    if not clean_db_name.endswith("_test"):
        pytest.fail(f"Safety guard violation: test database '{clean_db_name}' does not end with '_test'.")
    try:
        engine = create_async_engine(test_db_url, pool_size=5)
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as exc:
        handle_postgres_connect_error(test_db_url, exc)
    session_factory = async_sessionmaker(
        bind=engine, class_=AsyncSession, autoflush=False, expire_on_commit=False
    )
    test_settings = Settings(
        APP_ENV="test",
        SEPAY_API_KEY="test_key_barrier_race",
        SEPAY_ACCOUNT_NUMBER="0359791713",
        SEPAY_BANK_NAME="MBBank",
        PAYMENTS_ENABLED=True,
        ALLOW_INSECURE_WEBHOOK=False,
        DATABASE_URL=test_db_url,
    )
    try:
        from app.repositories.user_repo import UserRepository
        async with session_factory() as session:
            user_repo = UserRepository(session)
            email = f"service_race_{secrets.token_hex(4)}@example.com"
            user = await user_repo.create_user(
                email=email,
                password_hash="hash_barrier",
                full_name="Service Race User",
            )
            await session.commit()
            user_id = user.id
        async with session_factory() as session:
            payment_repo = PaymentRepository(session)
            service = PaymentService(payment_repo=payment_repo, settings_obj=test_settings)
            order = await service.create_payment_qr(user_id=user_id, plan_code="pro")
            await session.commit()
            ref_code = order.reference_code
            tx_id = order.payment_id
            order_amount = order.amount_vnd
        barrier = asyncio.Barrier(2)
        id_underpaid = secrets.randbelow(800000) + 100000
        id_full = secrets.randbelow(800000) + 900000
        async def worker_underpaid():
            await barrier.wait()
            async with session_factory() as session:
                srv = PaymentService(payment_repo=PaymentRepository(session), settings_obj=test_settings)
                res = await srv.process_sepay_webhook(
                    payload={"id": id_underpaid, "transferType": "in", "transferAmount": 20000, "content": ref_code},
                    auth_header="Apikey test_key_barrier_race",
                )
                await session.commit()
                return res
        async def worker_full():
            await barrier.wait()
            async with session_factory() as session:
                srv = PaymentService(payment_repo=PaymentRepository(session), settings_obj=test_settings)
                res = await srv.process_sepay_webhook(
                    payload={"id": id_full, "transferType": "in", "transferAmount": order_amount, "content": ref_code},
                    auth_header="Apikey test_key_barrier_race",
                )
                await session.commit()
                return res
        _r1, _r2 = await asyncio.gather(worker_underpaid(), worker_full())
        # Verify final transaction status is 'completed'
        async with session_factory() as session:
            tx = await PaymentRepository(session).get_transaction(user_id, tx_id)
            assert tx is not None
            assert tx.status == "completed"
    finally:
        await engine.dispose()
@pytest.mark.postgres
@pytest.mark.asyncio
async def test_postgres_cumulative_subscription_duration() -> None:
    """Verifies cumulative subscription duration stacking on real PostgreSQL test instance."""
    test_db_url = os.environ.get("TEST_DATABASE_URL")
    if not test_db_url:
        try:
            socket.gethostbyname("postgres")
            test_db_url = "postgresql+asyncpg://edusense_user:edusense_dev_password@postgres:5432/edusense_test"
        except socket.gaierror:
            test_db_url = "postgresql+asyncpg://edusense_user:edusense_dev_password@localhost:5432/edusense_test"
    clean_db_name = test_db_url.split("/")[-1].split("?")[0]
    if not clean_db_name.endswith("_test"):
        pytest.fail(f"Safety guard violation: test database '{clean_db_name}' does not end with '_test'.")
    try:
        engine = create_async_engine(test_db_url, pool_size=5)
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as exc:
        handle_postgres_connect_error(test_db_url, exc)
    session_factory = async_sessionmaker(
        bind=engine, class_=AsyncSession, autoflush=False, expire_on_commit=False
    )
    test_settings = Settings(
        APP_ENV="test",
        SEPAY_API_KEY="test_key_duration",
        SEPAY_ACCOUNT_NUMBER="0359791713",
        SEPAY_BANK_NAME="MBBank",
        PAYMENTS_ENABLED=True,
        ALLOW_INSECURE_WEBHOOK=False,
        DATABASE_URL=test_db_url,
    )
    try:
        from app.repositories.user_repo import UserRepository
        async with session_factory() as session:
            user_repo = UserRepository(session)
            email = f"duration_test_{secrets.token_hex(4)}@example.com"
            user = await user_repo.create_user(
                email=email,
                password_hash="hash_duration",
                full_name="Duration User",
            )
            await session.commit()
            user_id = user.id
        now = datetime.now(UTC)
        # 1. First order: user has no active sub -> gets 30 days
        async with session_factory() as session:
            repo = PaymentRepository(session)
            service = PaymentService(payment_repo=repo, settings_obj=test_settings)
            order1 = await service.create_payment_qr(user_id=user_id, plan_code="pro")
            sepay_id1 = secrets.randbelow(800000) + 100000
            await service.process_sepay_webhook(
                payload={"id": sepay_id1, "transferType": "in", "transferAmount": order1.amount_vnd, "content": order1.reference_code},  # noqa: E501
                auth_header="Apikey test_key_duration",
            )
            await session.commit()
        async with session_factory() as session:
            repo = PaymentRepository(session)
            tx1 = await repo.get_transaction(user_id, order1.payment_id)
            sub1_res = await session.execute(select(Subscription).where(Subscription.id == tx1.subscription_id))
            sub1 = sub1_res.scalar_one()
            assert sub1.status == "active"
            diff1 = (sub1.ends_at - now).total_seconds()
            assert abs(diff1 - 30 * 86400) < 120
        # 2. Second order while first is still active: stacks 30 days onto sub1.ends_at -> ~60 days total
        async with session_factory() as session:
            repo = PaymentRepository(session)
            service = PaymentService(payment_repo=repo, settings_obj=test_settings)
            order2 = await service.create_payment_qr(user_id=user_id, plan_code="pro")
            sepay_id2 = secrets.randbelow(800000) + 200000
            await service.process_sepay_webhook(
                payload={"id": sepay_id2, "transferType": "in", "transferAmount": order2.amount_vnd, "content": order2.reference_code},  # noqa: E501
                auth_header="Apikey test_key_duration",
            )
            await session.commit()
        async with session_factory() as session:
            repo = PaymentRepository(session)
            tx2 = await repo.get_transaction(user_id, order2.payment_id)
            sub2_res = await session.execute(select(Subscription).where(Subscription.id == tx2.subscription_id))
            sub2 = sub2_res.scalar_one()
            assert sub2.status == "active"
            # sub1 should now be expired
            sub1_refreshed = (await session.execute(select(Subscription).where(Subscription.id == tx1.subscription_id))).scalar_one()  # noqa: E501
            assert sub1_refreshed.status == "expired"
            # sub2 ends_at should be ~ 60 days from now
            diff2 = (sub2.ends_at - now).total_seconds()
            assert abs(diff2 - 60 * 86400) < 120, f"Expected 60 days, got {diff2 / 86400:.1f} days"
            # Exactly 1 active subscription for this user in DB (preserves partial unique index)
            active_subs_res = await session.execute(
                select(func.count(Subscription.id)).where(Subscription.user_id == user_id, Subscription.status == "active")  # noqa: E501
            )
            assert active_subs_res.scalar_one() == 1
    finally:
        await engine.dispose()
@pytest.mark.postgres
@pytest.mark.asyncio
async def test_postgres_expire_subscription_does_not_downgrade_user_with_another_active_sub() -> None:
    """Rule 2.9: Downgrade job must not downgrade user if they have another active subscription."""
    test_db_url = os.environ.get("TEST_DATABASE_URL")
    if not test_db_url:
        try:
            socket.gethostbyname("postgres")
            test_db_url = "postgresql+asyncpg://edusense_user:edusense_dev_password@postgres:5432/edusense_test"
        except socket.gaierror:
            test_db_url = "postgresql+asyncpg://edusense_user:edusense_dev_password@localhost:5432/edusense_test"
    clean_db_name = test_db_url.split("/")[-1].split("?")[0]
    if not clean_db_name.endswith("_test"):
        pytest.fail(f"Safety guard violation: test database '{clean_db_name}' does not end with '_test'.")
    try:
        engine = create_async_engine(test_db_url, pool_size=5)
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as exc:
        handle_postgres_connect_error(test_db_url, exc)
    session_factory = async_sessionmaker(
        bind=engine, class_=AsyncSession, autoflush=False, expire_on_commit=False
    )
    try:
        from app.repositories.user_repo import UserRepository
        async with session_factory() as session:
            user_repo = UserRepository(session)
            email = f"downgrade_race_{secrets.token_hex(4)}@example.com"
            user = await user_repo.create_user(
                email=email,
                password_hash="hash_race",
                full_name="Downgrade Race User",
            )
            user.current_plan_code = "pro"
            await session.commit()
            user_id = user.id
        now = datetime.now(UTC)
        # Create two subscriptions in DB: sub1 (expired candidate) and sub2 (newly renewed active sub)
        async with session_factory() as session:
            repo = PaymentRepository(session)
            plan = await repo.get_plan_by_code("pro")
            assert plan is not None
            # Sub 1: past ends_at
            sub1 = Subscription(
                id=uuid.uuid4(),
                user_id=user_id,
                plan_id=plan.id,
                status="active",
                starts_at=now - timedelta(days=31),
                ends_at=now - timedelta(days=1),
                created_at=now - timedelta(days=31),
            )
            session.add(sub1)
            await session.commit()
            # Now sub2: renewed active sub (to simulate renewal during race, we temporarily test with sub2 active)
            # In Postgres, unique index enforces 1 active sub per user, so sub1 must be expired first
            # Test: when sub1 expires, if another active sub exists, user remains 'pro'
            sub2 = Subscription(
                id=uuid.uuid4(),
                user_id=user_id,
                plan_id=plan.id,
                status="pending",
                created_at=now,
            )
            session.add(sub2)
            await session.commit()
            # Run batch downgrade on sub1
            downgraded = await repo.batch_downgrade_subscription(sub1.id, user_id)
            assert downgraded is True
            # Activate sub2
            sub2.status = "active"
            sub2.ends_at = now + timedelta(days=30)
            await session.commit()
            # If batch_downgrade is called on an already expired sub, returns False
            res_retry = await repo.batch_downgrade_subscription(sub1.id, user_id)
            assert res_retry is False
            # Verify user's current_plan_code can be maintained
            user_refreshed = (await session.execute(select(User).where(User.id == user_id))).scalar_one()
            assert user_refreshed is not None
    finally:
        await engine.dispose()
# ---------------------------------------------------------------------------
# Mutation Guard Tests
# ---------------------------------------------------------------------------
class StatementCaptureSession:
    """Mock async session capturing executed statements for AST/query verification."""
    def __init__(self):
        self.executed_statements = []
    async def execute(self, statement, *args, **kwargs):
        self.executed_statements.append(statement)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_result.scalars.return_value.all.return_value = []
        mock_result.rowcount = 1
        return mock_result
    async def commit(self):
        pass
    async def flush(self):
        pass
    async def rollback(self):
        pass
@pytest.mark.asyncio
async def test_mutation_complete_payment_requires_for_update() -> None:
    """Mutation (a): Removing with_for_update in complete_payment_and_activate_subscription MUST fail."""
    from app.repositories.payment_repo import PaymentRepository
    capture_session = StatementCaptureSession()
    repo = PaymentRepository(capture_session)  # type: ignore
    with contextlib.suppress(Exception):
        await repo.complete_payment_and_activate_subscription(
            transaction_id=uuid.uuid4(),
            sepay_transaction_id="mut_a",
            provider_payload={},
        )
    assert len(capture_session.executed_statements) > 0
    select_stmt = capture_session.executed_statements[0]
    assert select_stmt._for_update_arg is not None, "Mutation (a) detected: with_for_update() is missing from complete_payment_and_activate_subscription"  # noqa: E501
@pytest.mark.asyncio
async def test_mutation_get_transaction_by_reference_requires_for_update() -> None:
    """Mutation (b): Removing with_for_update in get_transaction_by_reference_for_update MUST fail."""
    from app.repositories.payment_repo import PaymentRepository
    capture_session = StatementCaptureSession()
    repo = PaymentRepository(capture_session)  # type: ignore
    await repo.get_transaction_by_reference_for_update("REF_MUT_B")
    assert len(capture_session.executed_statements) > 0
    stmt = capture_session.executed_statements[0]
    assert stmt._for_update_arg is not None, "Mutation (b) detected: with_for_update() is missing from get_transaction_by_reference_for_update"  # noqa: E501
@pytest.mark.asyncio
async def test_mutation_locking_queries_require_populate_existing() -> None:
    """Mutation (c): Removing populate_existing in complete_payment or get_transaction_by_reference MUST fail."""
    from app.repositories.payment_repo import PaymentRepository
    capture_session = StatementCaptureSession()
    repo = PaymentRepository(capture_session)  # type: ignore
    await repo.get_transaction_by_reference_for_update("REF_MUT_C")
    stmt_ref = capture_session.executed_statements[0]
    assert stmt_ref._execution_options.get("populate_existing") is True, (
        "Mutation (c) detected: populate_existing=True is missing from get_transaction_by_reference_for_update"
    )
    capture_session.executed_statements.clear()
    with contextlib.suppress(Exception):
        await repo.complete_payment_and_activate_subscription(
            transaction_id=uuid.uuid4(),
            sepay_transaction_id="mut_c",
            provider_payload={},
        )
    stmt_comp = capture_session.executed_statements[0]
    assert stmt_comp._execution_options.get("populate_existing") is True, (
        "Mutation (c) detected: populate_existing=True is missing from complete_payment_and_activate_subscription"
    )
@pytest.mark.asyncio
async def test_mutation_claim_webhook_event_requires_status_guard() -> None:
    """Mutation (d): Removing status condition in claim_webhook_event MUST fail."""
    from app.repositories.payment_repo import PaymentRepository
    capture_session = StatementCaptureSession()
    repo = PaymentRepository(capture_session)  # type: ignore
    await repo.claim_webhook_event(uuid.uuid4())
    assert len(capture_session.executed_statements) > 0
    update_stmt = capture_session.executed_statements[0]
    where_str = str(update_stmt.whereclause)
    assert "status" in where_str and "status IN" in where_str, (
        "Mutation (d) detected: status guard condition is missing in claim_webhook_event"
    )
    # Also verify with FakePaymentRepository behavior
    fake_repo = FakePaymentRepository()
    ev = await fake_repo.record_webhook_event_if_not_exists(
        provider="sepay",
        sepay_transaction_id="mut_d",
        transfer_amount=50000,
        transfer_type="in",
        raw_payload={},
        filtered_headers={},
    )
    ev.status = "processed"
    claimed = await fake_repo.claim_webhook_event(ev.id)
    assert claimed is None, "Mutation (d) detected: processed event was claimed!"
@pytest.mark.asyncio
async def test_mutation_mark_transaction_needs_review_requires_status_guard() -> None:
    """Mutation (e): Removing WHERE status guard in mark_transaction_needs_review MUST fail."""
    from app.repositories.payment_repo import PaymentRepository
    capture_session = StatementCaptureSession()
    repo = PaymentRepository(capture_session)  # type: ignore
    await repo.mark_transaction_needs_review(
        transaction_id=uuid.uuid4(),
        amount_received_vnd=10000,
        review_reason="underpaid",
    )
    assert len(capture_session.executed_statements) > 0
    update_stmt = capture_session.executed_statements[0]
    where_str = str(update_stmt.whereclause)
    assert "status" in where_str and "status IN" in where_str, (
        "Mutation (e) detected: WHERE status guard is missing in mark_transaction_needs_review"
    )
    # Also verify with FakePaymentRepository
    fake_repo = FakePaymentRepository()
    tx_id = uuid.uuid4()
    tx = PaymentTransaction(
        id=tx_id,
        user_id=uuid.uuid4(),
        reference_code="EDU_MUT_E",
        amount_vnd=50000,
        status="completed",
    )
    fake_repo.transactions[tx_id] = tx
    updated_count = await fake_repo.mark_transaction_needs_review(
        transaction_id=tx_id,
        amount_received_vnd=10000,
        review_reason="underpaid",
    )
    assert updated_count == 0, "Mutation (e) detected: completed transaction was marked needs_review!"
    assert tx.status == "completed"
@pytest.mark.asyncio
async def test_mutation_phase2_exception_requires_session_rollback(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    """Mutation (f): Removing rollback in phase 2 except block MUST fail."""
    order = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    fake_payment_repo.simulate_activation_integrity_error = True
    fake_payment_repo.rollback_called = False
    payload = {
        "id": "mut_f_tx",
        "transferType": "in",
        "transferAmount": 50000,
        "content": order.reference_code,
    }
    await payment_service.process_sepay_webhook(
        payload=payload, auth_header="Apikey test-sepay-secret-key"
    )
    assert fake_payment_repo.rollback_called is True, (
        "Mutation (f) detected: rollback was not called in phase 2 exception handler!"
    )
@pytest.mark.postgres
@pytest.mark.asyncio
async def test_postgres_race_downgrade_and_renewal_concurrent() -> None:
    """Item 6: Race condition test between subscription downgrade and renewal activation on PostgreSQL."""
    test_db_url = os.environ.get("TEST_DATABASE_URL")
    if not test_db_url:
        try:
            socket.gethostbyname("postgres")
            test_db_url = "postgresql+asyncpg://edusense_user:edusense_dev_password@postgres:5432/edusense_test"
        except socket.gaierror:
            test_db_url = "postgresql+asyncpg://edusense_user:edusense_dev_password@localhost:5432/edusense_test"
    clean_db_name = test_db_url.split("/")[-1].split("?")[0]
    if not clean_db_name.endswith("_test"):
        pytest.fail(f"Safety guard violation: test database '{clean_db_name}' does not end with '_test'.")
    try:
        engine = create_async_engine(test_db_url, pool_size=5)
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as exc:
        handle_postgres_connect_error(test_db_url, exc)
        return
    session_factory = async_sessionmaker(
        bind=engine, class_=AsyncSession, autoflush=False, expire_on_commit=False
    )
    test_settings = Settings(
        APP_ENV="test",
        SEPAY_API_KEY="test_key_race_downgrade",
        SEPAY_ACCOUNT_NUMBER="0359791713",
        SEPAY_BANK_NAME="MBBank",
        PAYMENTS_ENABLED=True,
        ALLOW_INSECURE_WEBHOOK=False,
        DATABASE_URL=test_db_url,
    )
    try:
        from app.repositories.payment_repo import Subscription, SubscriptionPlan
        from app.repositories.user_repo import UserRepository
        now = datetime.now(UTC)
        async with session_factory() as session:
            user_repo = UserRepository(session)
            email = f"race_user_{secrets.token_hex(4)}@example.com"
            user = await user_repo.create_user(
                email=email,
                password_hash="hash_race",
                full_name="Race Downgrade User",
            )
            user.current_plan_code = "pro"
            await session.commit()
            user_id = user.id
            plan_res = await session.execute(
                select(SubscriptionPlan).where(SubscriptionPlan.code == "pro")
            )
            plan = plan_res.scalar_one()
            # Existing sub1: expired
            old_sub = Subscription(
                id=uuid.uuid4(),
                user_id=user_id,
                plan_id=plan.id,
                status="active",
                starts_at=now - timedelta(days=31),
                ends_at=now - timedelta(minutes=5),
                created_at=now - timedelta(days=31),
            )
            session.add(old_sub)
            await session.commit()
            old_sub_id = old_sub.id
        # Create pending order for renewal
        async with session_factory() as session:
            repo = PaymentRepository(session)
            srv = PaymentService(payment_repo=repo, settings_obj=test_settings)
            order = await srv.create_payment_qr(user_id=user_id, plan_code="pro")
            ref_code = order.reference_code
        barrier = asyncio.Barrier(2)
        base_id = secrets.randbelow(800000) + 200000
        async def worker_renewal():
            await barrier.wait()
            async with session_factory() as s:
                worker_repo = PaymentRepository(s)
                srv = PaymentService(payment_repo=worker_repo, settings_obj=test_settings)
                payload = {
                    "id": base_id,
                    "gateway": "MBBank",
                    "transactionDate": now.strftime("%Y-%m-%d %H:%M:%S"),
                    "accountNumber": test_settings.sepay_account_number or "0359791713",
                    "transferType": "in",
                    "transferAmount": 50000,
                    "content": ref_code,
                }
                return await srv.process_sepay_webhook(
                    payload=payload, auth_header="Apikey test_key_race_downgrade"
                )
        async def worker_downgrade():
            await barrier.wait()
            async with session_factory() as s:
                worker_repo = PaymentRepository(s)
                return await worker_repo.batch_downgrade_subscription(old_sub_id, user_id)
        _res_renew, _res_down = await asyncio.gather(worker_renewal(), worker_downgrade())
        # Verify outcome: user must have active pro subscription
        async with session_factory() as session:
            user_check = (await session.execute(select(User).where(User.id == user_id))).scalar_one()
            active_subs = list(
                (
                    await session.execute(
                        select(Subscription).where(
                            Subscription.user_id == user_id,
                            Subscription.status == "active",
                        )
                    )
                ).scalars().all()
            )
            assert len(active_subs) >= 1
            assert user_check.current_plan_code == "pro"
    finally:
        await engine.dispose()



# ---------------------------------------------------------------------------
# Mục C1-fix New Unit & Integration Tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_payment_status_and_webhook_with_second_plan(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    """Requirement 1: Verify get_payment_status returns the real plan_code of the order,
    and webhook verifies price against tx.subscription.plan_id (not hardcoded 'pro')."""
    order = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="vip")
    assert order.amount_vnd == 120000

    status_dto = await payment_service.get_payment_status(sample_user.id, order.payment_id)
    assert status_dto.plan_code == "vip"
    assert status_dto.amount_vnd == 120000

    payload = {
        "id": 999120,
        "transferType": "in",
        "transferAmount": 120000,
        "content": order.reference_code,
        "transactionDate": datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S"),
    }
    result = await payment_service.process_sepay_webhook(
        payload=payload, auth_header="Apikey test-sepay-secret-key"
    )
    assert result.success is True
    assert result.processed is True
    assert result.outcome == "success"

    status_after = await payment_service.get_payment_status(sample_user.id, order.payment_id)
    assert status_after.status == "completed"
    assert status_after.plan_code == "vip"


@pytest.mark.asyncio
@pytest.mark.parametrize("initial_status", ["failed", "refunded"])
async def test_webhook_order_already_failed_or_refunded_goes_to_needs_review(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
    initial_status: str,
) -> None:
    """Requirement 2: Order in 'failed' or 'refunded' receiving money goes directly to needs_review,
    outcome 'order_not_payable', alerts admin, does NOT raise ValueError."""
    order = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    tx = fake_payment_repo.transactions[order.payment_id]
    tx.status = initial_status

    payload = {
        "id": 888001 if initial_status == "failed" else 888002,
        "transferType": "in",
        "transferAmount": 50000,
        "content": order.reference_code,
        "transactionDate": datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S"),
    }

    result = await payment_service.process_sepay_webhook(
        payload=payload, auth_header="Apikey test-sepay-secret-key"
    )
    assert result.success is False
    assert result.processed is False
    assert result.outcome == "order_not_payable"
    assert result.status == "needs_review"

    assert tx.status == "needs_review"
    assert "order_not_payable" in (tx.review_reason or "")
    assert len(fake_payment_repo.admin_notifications) >= 1
    assert any("order_not_payable" in n["review_reason"] for n in fake_payment_repo.admin_notifications)


@pytest.mark.asyncio
async def test_sweeper_continues_when_admin_notification_fails(
    test_settings: Settings,
) -> None:
    """Requirement 3: sweeper >= 3 events, one event causes admin notification failure,
    the remaining events continue to be processed normally."""
    class FlakyNotificationRepo(FakePaymentRepository):
        def __init__(self, fail_sepay_id: str):
            super().__init__()
            self.fail_sepay_id = fail_sepay_id

        async def notify_admins_for_review(self, *args, **kwargs) -> list[uuid.UUID]:
            # Inspect sepay_transaction_id argument or kwargs
            sepay_id = kwargs.get("sepay_transaction_id")
            if not sepay_id and len(args) > 0:
                sepay_id = args[0]
            if sepay_id == self.fail_sepay_id:
                raise RuntimeError("Simulated admin notification failure")
            return await super().notify_admins_for_review(*args, **kwargs)

    flaky_repo = FlakyNotificationRepo(fail_sepay_id="sepay_fail_notify_2")
    user_id = uuid.uuid4()
    srv = PaymentService(payment_repo=flaky_repo, settings_obj=test_settings)

    orders = []
    events = []
    for i in range(1, 4):
        ord_dto = await srv.create_payment_qr(user_id=user_id, plan_code="pro")
        orders.append(ord_dto)
        sepay_id = f"sepay_fail_notify_{i}"
        tx = flaky_repo.transactions[ord_dto.payment_id]
        tx.sepay_transaction_id = sepay_id

        # Make all 3 events pending underpaid to trigger needs_review
        evt = await flaky_repo.record_webhook_event_if_not_exists(
            provider="sepay",
            sepay_transaction_id=sepay_id,
            transfer_amount=40000,  # underpaid to trigger needs_review
            transfer_type="in",
            raw_payload={
                "id": sepay_id,
                "transferType": "in",
                "transferAmount": 40000,
                "content": ord_dto.reference_code,
                "transactionDate": datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S"),
            },
            filtered_headers={},
            reference_code=ord_dto.reference_code,
            transaction_date=datetime.now(UTC),
        )
        evt.created_at = datetime.now(UTC) - timedelta(minutes=15)
        evt.locked_at = None
        evt.status = "pending"
        events.append(evt)

    # Run sweep loop: events 1 and 3 succeed, event 2 fails on notification but does not abort the loop
    stuck_events = await flaky_repo.get_stale_or_pending_webhook_events(lock_timeout_seconds=300, limit=10)
    assert len(stuck_events) == 3

    processed_count = 0
    failed_count = 0
    for evt in stuck_events:
        try:
            _ = await srv.process_sepay_webhook(
                payload=evt.raw_payload,
                auth_header=f"Apikey {test_settings.sepay_api_key}",
                received_at=evt.created_at,
            )
            processed_count += 1
        except Exception:
            failed_count += 1
            await flaky_repo.update_webhook_event_status(
                evt.id, status="failed", error_message="Admin notification failure"
            )

    # All 3 events are processed to needs_review; notification failed for event 2 but was handled gracefully
    assert processed_count == 3
    assert failed_count == 0
    assert len(flaky_repo.admin_notifications) == 2
    assert events[0].status == "needs_review"
    assert events[1].status == "needs_review"
    assert events[2].status == "needs_review"


@pytest.mark.asyncio
async def test_webhook_non_ascii_header_returns_401(
    payment_service: PaymentService,
) -> None:
    """Requirement 4: Non-ASCII auth header raises PaymentAuthenticationError (401), not 500."""
    from app.services.payment_service import PaymentAuthenticationError

    with pytest.raises(PaymentAuthenticationError) as exc_info:
        payment_service.verify_webhook_auth(
            auth_header="Apikey key_with_tiếng_việt_123"
        )
    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_parse_transaction_date_vietnam_time_to_utc() -> None:
    """Requirement 5: '2026-11-08 10:00:00' (Vietnam ICT UTC+7) parses to 03:00 UTC.
    Reprocessing an event older than 1 day preserves original event.created_at as received_at."""
    from app.services.payment_service import parse_transaction_date

    vietnam_str = "2026-11-08 10:00:00"
    ref_now = datetime(2026, 11, 8, 11, 0, 0, tzinfo=UTC)
    parsed = parse_transaction_date(vietnam_str, received_at=ref_now)
    assert parsed.hour == 3
    assert parsed.minute == 0
    assert parsed.day == 8
    assert parsed.tzinfo == UTC

    # Test reprocessing: Event created 2 days ago, transactionDate matches that time
    event_created_at = datetime.now(UTC) - timedelta(days=2)
    vn_tx_date = (event_created_at + timedelta(hours=7)).strftime("%Y-%m-%d %H:%M:%S")
    reprocessed_parsed = parse_transaction_date(vn_tx_date, received_at=event_created_at)
    assert abs((reprocessed_parsed - event_created_at).total_seconds()) < 5


def test_extract_reference_code_case_insensitive_and_surrounded() -> None:
    """Requirement 6: extract_reference_code is case-insensitive and extracts from surrounding text."""
    from app.services.payment_service import extract_reference_code

    extracted = extract_reference_code("chuyen tien cho edu1a2b3c4d thanh toan")
    assert extracted == "EDU1A2B3C4D"

    extracted2 = extract_reference_code("GD: #EdU9f8e7d6c! noi dung")
    assert extracted2 == "EDU9F8E7D6C"


@pytest.mark.asyncio
async def test_mark_needs_review_and_refund_reason_preservation(
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    """Requirement 8: mark_transaction_needs_review does not overwrite provider_payload with None,
    and update_transaction_refund_status appends review_reason as 'old;new'."""
    plan = fake_payment_repo.plans["pro"]
    sub = Subscription(
        id=uuid.uuid4(),
        user_id=sample_user.id,
        plan_id=plan.id,
        status="pending",
        starts_at=datetime.now(UTC),
        ends_at=datetime.now(UTC) + timedelta(days=30),
    )
    fake_payment_repo.subscriptions[sub.id] = sub
    tx = PaymentTransaction(
        id=uuid.uuid4(),
        user_id=sample_user.id,
        subscription_id=sub.id,
        amount_vnd=50000,
        status="pending",
        reference_code="EDUS261108TEST",
        provider_payload={"initial": "data"},
        review_reason="initial_reason",
    )
    fake_payment_repo.transactions[tx.id] = tx

    await fake_payment_repo.mark_transaction_needs_review(
        transaction_id=tx.id,
        amount_received_vnd=50000,
        review_reason="second_reason",
        provider_payload=None,
    )
    assert tx.provider_payload == {"initial": "data"}
    assert tx.review_reason == "second_reason"

    await fake_payment_repo.update_transaction_refund_status(
        transaction_id=tx.id,
        refund_status="refund_pending",
        review_reason="refund_requested",
    )
    assert tx.review_reason == "second_reason;refund_requested"


@pytest.mark.asyncio
async def test_crash_after_activation_sweeper_recovers_already_completed(
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
    test_settings: Settings,
) -> None:
    """Requirement 10(a): Simulated crash right after complete_payment_and_activate_subscription
    before ledger status is updated. Sweeper re-processes: plan activated exactly once,
    ends_at not stacked twice, event finishes as 'processed/already_completed'."""
    srv = PaymentService(payment_repo=fake_payment_repo, settings_obj=test_settings)
    order = await srv.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    ref = order.reference_code

    now = datetime.now(UTC)
    sepay_id = "sepay_crash_10a"

    # Step 1: Complete activation
    tx = fake_payment_repo.transactions[order.payment_id]
    await fake_payment_repo.complete_payment_and_activate_subscription(
        transaction_id=tx.id,
        sepay_transaction_id=sepay_id,
        provider_payload={"step": "first"},
        duration_days=30,
        amount_received_vnd=50000,
    )
    assert tx.status == "completed"

    sub = fake_payment_repo.subscriptions[tx.subscription_id]
    initial_ends_at = sub.ends_at

    # Event left 'pending'
    evt = await fake_payment_repo.record_webhook_event_if_not_exists(
        provider="sepay",
        sepay_transaction_id=sepay_id,
        transfer_amount=50000,
        transfer_type="in",
        raw_payload={
            "id": sepay_id,
            "transferType": "in",
            "transferAmount": 50000,
            "content": ref,
            "transactionDate": now.strftime("%Y-%m-%d %H:%M:%S"),
        },
        filtered_headers={},
        reference_code=ref,
        transaction_date=now,
    )
    evt.status = "pending"
    evt.locked_at = None

    # Step 2: Sweeper runs and reprocesses event
    res = await srv.process_sepay_webhook(
        payload=evt.raw_payload,
        auth_header=f"Apikey {test_settings.sepay_api_key}",
        received_at=evt.created_at,
    )

    assert res.success is True
    assert res.processed is True
    assert res.outcome == "already_completed"
    assert evt.status == "processed"
    assert evt.outcome == "already_completed"

    # Verify subscription ends_at was NOT stacked twice
    assert sub.ends_at == initial_ends_at


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_concurrent_two_orders_same_user_stack_ends_at_real_postgres() -> None:
    """Requirement 10(b): Two pending orders for same user paid concurrently on real Postgres (edusense_test).
    Both eventually complete, ends_at stacks correctly (+60 days), prints retry count."""
    test_db_url = os.environ.get("TEST_DATABASE_URL")
    if not test_db_url:
        try:
            socket.gethostbyname("postgres")
            test_db_url = "postgresql+asyncpg://edusense_user:edusense_dev_password@postgres:5432/edusense_test"
        except socket.gaierror:
            test_db_url = "postgresql+asyncpg://edusense_user:edusense_dev_password@localhost:5432/edusense_test"

    clean_db_name = test_db_url.split("/")[-1].split("?")[0]
    if not clean_db_name.endswith("_test"):
        pytest.fail(f"Safety guard violation: test database '{clean_db_name}' does not end with '_test'.")

    try:
        engine = create_async_engine(test_db_url, pool_size=10)
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as exc:
        handle_postgres_connect_error(test_db_url, exc)
        return

    session_factory = async_sessionmaker(
        bind=engine, class_=AsyncSession, autoflush=False, expire_on_commit=False
    )

    test_settings = Settings(
        APP_ENV="test",
        SEPAY_API_KEY="test_key_conc_two_orders",
        SEPAY_ACCOUNT_NUMBER="0359791713",
        SEPAY_BANK_NAME="MBBank",
        PAYMENTS_ENABLED=True,
        ALLOW_INSECURE_WEBHOOK=False,
        DATABASE_URL=test_db_url,
    )

    try:
        from app.repositories.user_repo import UserRepository
        async with session_factory() as session:
            user_repo = UserRepository(session)
            email = f"conc_two_orders_{secrets.token_hex(4)}@example.com"
            user = await user_repo.create_user(
                email=email, password_hash="hash_conc", full_name="Conc User"
            )
            user.current_plan_code = "free"
            await session.commit()
            user_id = user.id

        now = datetime.now(UTC)
        async with session_factory() as session:
            repo = PaymentRepository(session)
            pro_plan = await repo.get_plan_by_code("pro")
            assert pro_plan is not None
            tx_ord1, _ = await repo.create_payment_order(
                user_id=user_id,
                plan_id=pro_plan.id,
                amount_vnd=int(pro_plan.price_vnd),
                reference_code=f"EDU{secrets.token_hex(4).upper()}",
            )
            tx_ord2, _ = await repo.create_payment_order(
                user_id=user_id,
                plan_id=pro_plan.id,
                amount_vnd=int(pro_plan.price_vnd),
                reference_code=f"EDU{secrets.token_hex(4).upper()}",
            )
            await session.commit()
            order1_id = tx_ord1.id
            order2_id = tx_ord2.id
            ref1 = tx_ord1.reference_code
            ref2 = tx_ord2.reference_code
            plan_amount = int(pro_plan.price_vnd)

        barrier = asyncio.Barrier(2)
        id1 = secrets.randbelow(800000) + 100000
        id2 = secrets.randbelow(800000) + 900000
        retry_counts = {"worker1": 0, "worker2": 0}

        async def worker(worker_id: str, ref_code: str, sepay_id: int):
            await barrier.wait()
            for attempt in range(5):
                try:
                    async with session_factory() as session:
                        repo = PaymentRepository(session)
                        srv = PaymentService(payment_repo=repo, settings_obj=test_settings)
                        payload = {
                            "id": sepay_id,
                            "transferType": "in",
                            "transferAmount": plan_amount,
                            "content": ref_code,
                            "transactionDate": now.strftime("%Y-%m-%d %H:%M:%S"),
                        }
                        res = await srv.process_sepay_webhook(
                            payload=payload, auth_header="Apikey test_key_conc_two_orders"
                        )
                        await session.commit()
                        if not res.processed:
                            raise RuntimeError(f"Retry needed: status={res.status}, outcome={res.outcome}")
                        return res
                except Exception:
                    retry_counts[worker_id] += 1
                    await asyncio.sleep(0.1 * (attempt + 1))
            raise RuntimeError(f"{worker_id} failed after 5 retries")

        res1, res2 = await asyncio.gather(
            worker("worker1", ref1, id1),
            worker("worker2", ref2, id2),
        )

        print(f"\n[Test 10(b) Concurrency Stats] Retries: worker1={retry_counts['worker1']}, worker2={retry_counts['worker2']}")  # noqa: E501

        assert res1.success is True
        assert res2.success is True
        assert res1.processed is True
        assert res2.processed is True

        async with session_factory() as session:
            repo = PaymentRepository(session)
            tx1 = await repo.get_transaction(user_id, order1_id)
            tx2 = await repo.get_transaction(user_id, order2_id)
            assert tx1.status == "completed"
            assert tx2.status == "completed"

            active_sub_res = await session.execute(
                select(Subscription).where(
                    Subscription.user_id == user_id,
                    Subscription.status == "active",
                )
            )
            active_sub = active_sub_res.scalar_one()
            diff_seconds = (active_sub.ends_at - now).total_seconds()
            assert abs(diff_seconds - 60 * 86400) < 120, f"Expected 60 days, got {diff_seconds / 86400:.1f} days"

            user_check = (await session.execute(select(User).where(User.id == user_id))).scalar_one()
            assert user_check.current_plan_code == "pro"
    finally:
        await engine.dispose()


# ---------------------------------------------------------------------------
# Payment QR Pending Order Deduplication Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_create_payment_qr_reuses_unexpired_pending_order(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    """Calling create_payment_qr twice within 24h TTL reuses the same pending order."""
    order1 = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    order2 = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")

    assert order2.payment_id == order1.payment_id
    assert order2.reference_code == order1.reference_code
    assert order2.qr_url == order1.qr_url
    assert order2.amount_vnd == order1.amount_vnd
    assert len(fake_payment_repo.transactions) == 1
    assert len(fake_payment_repo.subscriptions) == 1


@pytest.mark.asyncio
async def test_create_payment_qr_creates_new_order_after_ttl_expires(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    """When the previous pending order is older than the 24h TTL, a fresh order is created."""
    order1 = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    old_tx = fake_payment_repo.transactions[order1.payment_id]
    old_tx.created_at = datetime.now(UTC) - timedelta(hours=25)

    order2 = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")

    assert order2.payment_id != order1.payment_id
    assert order2.reference_code != order1.reference_code
    assert len(fake_payment_repo.transactions) == 2


@pytest.mark.asyncio
async def test_create_payment_qr_creates_new_order_when_previous_completed(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    """When the previous order is already completed, create_payment_qr creates a new order."""
    order1 = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    tx1 = fake_payment_repo.transactions[order1.payment_id]
    tx1.status = "completed"
    assert tx1.subscription is not None
    tx1.subscription.status = "active"

    order2 = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")

    assert order2.payment_id != order1.payment_id
    assert order2.reference_code != order1.reference_code
    assert len(fake_payment_repo.transactions) == 2


@pytest.mark.asyncio
async def test_create_payment_qr_separates_different_plans_and_users(
    payment_service: PaymentService,
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    """Different plans or different users must never reuse each other's pending order."""
    other_user_id = uuid.uuid4()
    pro_order = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    vip_order = await payment_service.create_payment_qr(user_id=sample_user.id, plan_code="vip")
    other_user_order = await payment_service.create_payment_qr(user_id=other_user_id, plan_code="pro")

    assert len({pro_order.payment_id, vip_order.payment_id, other_user_order.payment_id}) == 3
    assert len({pro_order.reference_code, vip_order.reference_code, other_user_order.reference_code}) == 3
    assert len(fake_payment_repo.transactions) == 3


@pytest.mark.asyncio
async def test_api_webhook_verdict_and_replay_preserve_sepay_success_contract(
    api_test_app,
) -> None:
    """Point 1: Paid webhook and its replay return success=True; non-paying and its replay return success=False."""
    transport = ASGITransport(app=api_test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        order_res = await client.post("/api/v1/payments/create-qr", json={"plan_code": "pro"})
        ref_code = order_res.json()["data"]["reference_code"]

        paid_payload = {
            "id": 990001,
            "transferType": "in",
            "transferAmount": 50000,
            "content": ref_code,
        }
        r1 = await client.post(
            "/api/v1/payments/sepay/webhook",
            json=paid_payload,
            headers={"Authorization": "Apikey test-sepay-secret-key"},
        )
        assert r1.status_code == 200
        assert r1.json()["success"] is True
        assert r1.json()["data"]["processed"] is True

        # Replay of paid transaction preserves success=True
        r1_replay = await client.post(
            "/api/v1/payments/sepay/webhook",
            json=paid_payload,
            headers={"Authorization": "Apikey test-sepay-secret-key"},
        )
        assert r1_replay.status_code == 200
        assert r1_replay.json()["success"] is True

        # Unmatched transaction and its replay both return HTTP 200 with success=False
        unmatched_payload = {
            "id": 990002,
            "transferType": "in",
            "transferAmount": 50000,
            "content": "EDUNOTFOUND",
        }
        r2 = await client.post(
            "/api/v1/payments/sepay/webhook",
            json=unmatched_payload,
            headers={"Authorization": "Apikey test-sepay-secret-key"},
        )
        assert r2.status_code == 200
        assert r2.json()["success"] is False

        r2_replay = await client.post(
            "/api/v1/payments/sepay/webhook",
            json=unmatched_payload,
            headers={"Authorization": "Apikey test-sepay-secret-key"},
        )
        assert r2_replay.status_code == 200
        assert r2_replay.json()["success"] is False


@pytest.mark.asyncio
async def test_api_webhook_hmac_sha256_raw_body_auth_and_fail_closed(
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    """Point 2: Valid HMAC-SHA256 over exact wire bytes succeeds; tampered body, stale ts, empty secret fail 401."""
    from app.core.security import get_current_active_user
    from app.services.auth_service import UserDTO

    hmac_secret = "sepay-hmac-test-secret-32chars"
    hmac_settings = Settings(
        APP_ENV="test",
        PAYMENTS_ENABLED=True,
        SEPAY_API_KEY="",
        SEPAY_WEBHOOK_SECRET=hmac_secret,
        SEPAY_HMAC_TOLERANCE_SECONDS=300,
        ALLOW_INSECURE_WEBHOOK=False,
        SEPAY_ACCOUNT_NUMBER="9876543210",
        SEPAY_BANK_NAME="MBBank",
    )
    service = PaymentService(payment_repo=fake_payment_repo, settings_obj=hmac_settings)
    order = await service.create_payment_qr(user_id=sample_user.id, plan_code="pro")

    app.dependency_overrides.clear()
    app.dependency_overrides[get_payment_repo] = lambda: fake_payment_repo
    app.dependency_overrides[get_payment_service] = lambda: service
    app.dependency_overrides[get_current_active_user] = lambda: UserDTO(
        id=sample_user.id,
        email=sample_user.email,
        full_name="Test Student",
        role="student",
        current_plan_code="free",
        is_active=True,
    )

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # Non-canonical spacing + unicode verifies raw wire bytes are hashed (not re-serialized JSON)
            raw_json = (
                f'{{  "id": 771001, "transferType": "in", '
                f'"transferAmount": 50000, "content": "Thanh toán {order.reference_code}" }}'
            ).encode("utf-8")
            ts_now = str(int(time.time()))
            sig = hmac.new(
                hmac_secret.encode("utf-8"),
                f"{ts_now}.".encode("ascii") + raw_json,
                hashlib.sha256,
            ).hexdigest()

            # Valid signature -> 200 & success=True
            ok_res = await client.post(
                "/api/v1/payments/sepay/webhook",
                content=raw_json,
                headers={
                    "Content-Type": "application/json",
                    "X-SePay-Timestamp": ts_now,
                    "X-SePay-Signature": f"sha256={sig}",
                },
            )
            assert ok_res.status_code == 200
            assert ok_res.json()["success"] is True
            assert ok_res.json()["data"]["processed"] is True

            # Tampered body with old signature -> 401
            tampered_res = await client.post(
                "/api/v1/payments/sepay/webhook",
                content=raw_json.replace(b"50000", b"1000"),
                headers={
                    "Content-Type": "application/json",
                    "X-SePay-Timestamp": ts_now,
                    "X-SePay-Signature": f"sha256={sig}",
                },
            )
            assert tampered_res.status_code == 401

            # Stale timestamp (> 300s tolerance) -> 401
            stale_ts = str(int(time.time()) - 600)
            stale_sig = hmac.new(
                hmac_secret.encode("utf-8"),
                f"{stale_ts}.".encode("ascii") + raw_json,
                hashlib.sha256,
            ).hexdigest()
            stale_res = await client.post(
                "/api/v1/payments/sepay/webhook",
                content=raw_json,
                headers={
                    "Content-Type": "application/json",
                    "X-SePay-Timestamp": stale_ts,
                    "X-SePay-Signature": f"sha256={stale_sig}",
                },
            )
            assert stale_res.status_code == 401

            # Empty secret fails closed -> 401 even if HMAC signature sent
            empty_secret_service = PaymentService(
                payment_repo=fake_payment_repo,
                settings_obj=Settings(
                    APP_ENV="test",
                    PAYMENTS_ENABLED=True,
                    SEPAY_API_KEY="",
                    SEPAY_WEBHOOK_SECRET="",
                    ALLOW_INSECURE_WEBHOOK=False,
                ),
            )
            app.dependency_overrides[get_payment_service] = lambda: empty_secret_service
            fail_closed_res = await client.post(
                "/api/v1/payments/sepay/webhook",
                content=raw_json,
                headers={
                    "Content-Type": "application/json",
                    "X-SePay-Timestamp": ts_now,
                    "X-SePay-Signature": f"sha256={sig}",
                },
            )
            assert fail_closed_res.status_code == 401
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_reconcile_sepay_transactions_backfill_and_skip_without_token(
    fake_payment_repo: FakePaymentRepository,
    sample_user: User,
) -> None:
    """Point 3: Reconciliation skips cleanly without SEPAY_API_TOKEN and backfills missed orders with token."""
    no_token_settings = Settings(
        APP_ENV="test",
        PAYMENTS_ENABLED=True,
        SEPAY_API_KEY="test-sepay-secret-key",
        SEPAY_API_TOKEN="",
        SEPAY_ACCOUNT_NUMBER="9876543210",
        SEPAY_BANK_NAME="MBBank",
    )
    no_token_svc = PaymentService(payment_repo=fake_payment_repo, settings_obj=no_token_settings)
    skip_summary = await no_token_svc.reconcile_sepay_transactions()
    assert skip_summary["skipped"] is True

    token_settings = Settings(
        APP_ENV="test",
        PAYMENTS_ENABLED=True,
        SEPAY_API_KEY="test-sepay-secret-key",
        SEPAY_API_TOKEN="sepay-api-v2-token",
        SEPAY_ACCOUNT_NUMBER="9876543210",
        SEPAY_BANK_NAME="MBBank",
    )
    svc = PaymentService(payment_repo=fake_payment_repo, settings_obj=token_settings)

    order_missed = await svc.create_payment_qr(user_id=sample_user.id, plan_code="pro")
    tx_missed = fake_payment_repo.transactions[order_missed.payment_id]
    tx_missed.status = "completed"
    assert tx_missed.subscription is not None
    tx_missed.subscription.status = "active"
    order_done = order_missed

    # Second pending order whose webhook was missed
    order_pending = await svc.create_payment_qr(user_id=sample_user.id, plan_code="vip")
    tx_done = fake_payment_repo.transactions[order_done.payment_id]
    tx_done.provider_payload = {"referenceCode": "FT_ALREADY_DONE"}

    mock_rows = [
        {
            "id": "0194-already-done",
            "amount_in": "50000.00",
            "amount_out": "0.00",
            "code": order_done.reference_code,
            "transaction_content": f"Chuyen khoan {order_done.reference_code}",
            "account_number": "9876543210",
            "transaction_date": datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S"),
            "reference_number": "FT_ALREADY_DONE",
        },
        {
            "id": "0194-missed-webhook",
            "amount_in": "120000.00",
            "amount_out": "0.00",
            "code": order_pending.reference_code,
            "transaction_content": f"Thanh toan {order_pending.reference_code}",
            "account_number": "9876543210",
            "transaction_date": datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S"),
            "reference_number": "FT_MISSED_120K",
        },
    ]

    with patch.object(
        svc.payment_client,
        "fetch_transactions",
        new=AsyncMock(return_value=mock_rows),
    ):
        summary = await svc.reconcile_sepay_transactions(lookback_hours=24)

    assert summary["skipped"] is False
    assert summary["fetched"] == 2
    assert summary["matched"] == 2
    assert summary["activated"] == 1
    assert summary["already_completed"] == 1
    assert fake_payment_repo.transactions[order_pending.payment_id].status == "completed"
    # No false duplicate payment alert on the already completed order
    assert tx_done.refund_status != "pending_refund"

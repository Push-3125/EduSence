"""Regression tests for R-2: Phase 2 failure must NOT roll back Phase 1 webhook event ledger."""

from __future__ import annotations

import os
import socket
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.repositories.payment_repo import (
    PaymentRepository,
    PaymentWebhookEvent,
)
from app.repositories.user_repo import User
from app.services.payment_service import PaymentService


class _TransactionalFakeSession:
    """Minimal AsyncSession double enforcing outer rollback vs nested savepoint semantics."""

    def __init__(self, store: dict[uuid.UUID, dict[str, Any]]) -> None:
        self.store = store
        self.outer_rollback_calls = 0
        self.savepoint_enters = 0
        self.savepoint_rollbacks = 0

    @asynccontextmanager
    async def begin_nested(self):
        self.savepoint_enters += 1
        snapshot = {k: dict(v) for k, v in self.store.items()}
        try:
            yield self
        except BaseException:
            self.savepoint_rollbacks += 1
            self.store.clear()
            self.store.update(snapshot)
            raise

    async def rollback(self) -> None:
        self.outer_rollback_calls += 1
        # Outer rollback discards uncommitted Phase 1 rows (exact PostgreSQL behavior)
        self.store.clear()


class _SessionBackedFakePaymentRepo:
    """Fake PaymentRepository backed by _TransactionalFakeSession to test R-2 without Postgres."""

    def __init__(self) -> None:
        self.events_by_id: dict[uuid.UUID, dict[str, Any]] = {}
        self.session = _TransactionalFakeSession(self.events_by_id)
        self.admin_notifications: list[dict[str, Any]] = []
        self.fail_on_phase2_lookup = False

    async def rollback(self) -> None:
        await self.session.rollback()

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
        for row in self.events_by_id.values():
            if row["provider"] == provider and row["sepay_transaction_id"] == sepay_transaction_id:
                return PaymentWebhookEvent(**row)
        ev_id = uuid.uuid4()
        row = {
            "id": ev_id,
            "provider": provider,
            "sepay_transaction_id": sepay_transaction_id,
            "reference_code": reference_code,
            "transfer_amount": transfer_amount,
            "transfer_type": transfer_type,
            "transaction_date": transaction_date,
            "raw_payload": raw_payload,
            "filtered_headers": filtered_headers,
            "status": "pending",
            "outcome": None,
            "retry_count": 0,
            "created_at": datetime.now(UTC),
        }
        self.events_by_id[ev_id] = row
        return PaymentWebhookEvent(**row)

    async def claim_webhook_event(
        self, event_id: uuid.UUID, stale_threshold_seconds: int = 300
    ) -> PaymentWebhookEvent | None:
        row = self.events_by_id.get(event_id)
        if not row:
            return None
        row["status"] = "processing"
        row["locked_at"] = datetime.now(UTC)
        return PaymentWebhookEvent(**row)

    async def get_transaction_by_reference_for_update(self, reference_code: str) -> Any:
        if self.fail_on_phase2_lookup:
            raise RuntimeError("Transient DB error in Phase 2")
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
        row = self.events_by_id.get(event_id)
        if not row:
            # Mirrors real SQL UPDATE ... WHERE id = event_id affecting 0 rows if Phase 1 was wiped
            return
        row["status"] = status
        row["outcome"] = outcome
        row["error_message"] = error_message
        if increment_retry:
            row["retry_count"] = int(row.get("retry_count", 0)) + 1

    async def notify_admins_for_review(self, **kwargs: Any) -> list[uuid.UUID]:
        self.admin_notifications.append(kwargs)
        return []


@pytest.mark.asyncio
async def test_r2_phase2_exception_preserves_phase1_ledger_via_savepoint() -> None:
    """R-2: Phase 2 exception must roll back only savepoint, preserving Phase 1 event row with status='failed'."""
    repo = _SessionBackedFakePaymentRepo()
    repo.fail_on_phase2_lookup = True
    svc = PaymentService(
        payment_repo=repo,  # type: ignore[arg-type]
        settings_obj=Settings(
            app_env="test",
            payments_enabled=True,
            sepay_api_key="test-key",
            sepay_webhook_secret="",
        ),
    )
    payload = {
        "id": "r2_phase2_err_001",
        "transferType": "in",
        "transferAmount": 99000,
        "content": "Thanh toan EDUABCDEF01",
    }
    res = await svc.process_sepay_webhook(payload=payload, _skip_auth=True)
    assert res.status == "failed"
    assert repo.session.outer_rollback_calls == 0
    assert repo.session.savepoint_rollbacks == 1
    assert len(repo.events_by_id) == 1
    persisted = next(iter(repo.events_by_id.values()))
    assert persisted["status"] == "failed"
    assert persisted["retry_count"] == 1


@pytest.mark.asyncio
async def test_r2_phase2_validation_error_preserves_phase1_ledger_as_needs_review() -> None:
    """R-2: Phase 2 PaymentValidationError must preserve Phase 1 event row with status='needs_review'."""
    repo = _SessionBackedFakePaymentRepo()
    svc = PaymentService(
        payment_repo=repo,  # type: ignore[arg-type]
        settings_obj=Settings(
            app_env="test",
            payments_enabled=True,
            sepay_api_key="test-key",
            sepay_webhook_secret="",
        ),
    )
    payload = {
        "id": "r2_val_err_001",
        "transferType": "weird_direction",
        "transferAmount": 99000,
        "content": "Thanh toan EDUABCDEF01",
    }
    res = await svc.process_sepay_webhook(payload=payload, _skip_auth=True)
    assert res.status == "needs_review"
    assert res.outcome == "invalid_payload"
    assert repo.session.outer_rollback_calls == 0
    assert repo.session.savepoint_rollbacks == 1
    assert len(repo.events_by_id) == 1
    persisted = next(iter(repo.events_by_id.values()))
    assert persisted["status"] == "needs_review"
    assert persisted["outcome"] == "invalid_payload"


@pytest.mark.asyncio
async def test_r2_update_webhook_event_status_raises_if_zero_rows_affected() -> None:
    """R-2 defense-in-depth: PaymentRepository.update_webhook_event_status must not silently succeed on 0 rows."""
    mock_session = MagicMock()
    mock_result = MagicMock()
    mock_result.rowcount = 0
    mock_session.execute = AsyncMock(return_value=mock_result)
    mock_session.flush = AsyncMock()

    repo = PaymentRepository(mock_session)
    with pytest.raises(RuntimeError, match="not found"):
        await repo.update_webhook_event_status(uuid.uuid4(), status="failed", increment_retry=True)


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_r2_postgres_phase2_failure_persists_failed_webhook_event_on_commit() -> None:
    """R-2 live Postgres verification: Phase 2 exception rolls back Phase 2 only; Phase 1 ledger commits as failed."""
    test_db_url = os.environ.get("TEST_DATABASE_URL")
    if not test_db_url:
        try:
            socket.gethostbyname("postgres")
            test_db_url = "postgresql+asyncpg://edusense:edusense_dev_password@postgres:5432/edusense_test"
        except socket.gaierror:
            pytest.skip("TEST_DATABASE_URL not set and postgres host unreachable")

    engine = create_async_engine(test_db_url, echo=False)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    sepay_tx_id = f"r2_pg_err_{uuid.uuid4().hex[:10]}"
    user_id = uuid.uuid4()
    try:
        async with factory() as setup_session:
            user = User(
                id=user_id,
                email=f"r2_{uuid.uuid4().hex[:8]}@edusense.local",
                password_hash="not-used",
                is_active=True,
                is_email_verified=True,
                current_plan_code="free",
            )
            setup_session.add(user)
            await setup_session.flush()
            setup_repo = PaymentRepository(setup_session)
            pro_plan = await setup_repo.get_plan_by_code("pro")
            assert pro_plan is not None
            tx, _sub = await setup_repo.create_payment_order(
                user_id=user_id,
                plan_id=pro_plan.id,
                amount_vnd=pro_plan.price_vnd,
                reference_code=f"EDU{uuid.uuid4().hex[:8].upper()}",
            )
            ref_code = tx.reference_code
            amount_vnd = pro_plan.price_vnd
            await setup_session.commit()

        # Run webhook with simulated failure inside Phase 2 activation
        async with factory() as wh_session:
            repo = PaymentRepository(wh_session)
            svc = PaymentService(
                payment_repo=repo,
                settings_obj=Settings(
                    app_env="test",
                    payments_enabled=True,
                    sepay_api_key="test-key",
                    sepay_webhook_secret="",
                ),
            )
            with patch.object(
                repo,
                "complete_payment_and_activate_subscription",
                side_effect=RuntimeError("Simulated Phase 2 DB crash"),
            ):
                res = await svc.process_sepay_webhook(
                    payload={
                        "id": sepay_tx_id,
                        "transferType": "in",
                        "transferAmount": amount_vnd,
                        "content": f"Thanh toan {ref_code}",
                    },
                    _skip_auth=True,
                )
            assert res.status == "failed"
            await wh_session.commit()

        # Verify on a fresh session that the ledger row was committed as 'failed' with retry_count=1
        async with factory() as verify_session:
            ev = (
                await verify_session.execute(
                    select(PaymentWebhookEvent).where(
                        PaymentWebhookEvent.sepay_transaction_id == sepay_tx_id
                    )
                )
            ).scalar_one_or_none()
            assert ev is not None, "Phase 1 webhook event was wiped by Phase 2 rollback!"
            assert ev.status == "failed"
            assert ev.retry_count == 1
    finally:
        await engine.dispose()

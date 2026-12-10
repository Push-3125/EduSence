"""Regression tests for R-3: reconcile_sepay_transactions must isolate and commit each transaction independently."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from app.core.config import Settings
from app.services.payment_service import PaymentService, WebhookProcessResult


class _TrackingSession:
    """Fake AsyncSession tracking committed vs uncommitted writes across loop iterations."""

    def __init__(self) -> None:
        self.pending: list[str] = []
        self.committed: list[str] = []
        self.commit_count = 0
        self.rollback_count = 0

    async def commit(self) -> None:
        self.commit_count += 1
        self.committed.extend(self.pending)
        self.pending.clear()

    async def rollback(self) -> None:
        self.rollback_count += 1
        self.pending.clear()

    @asynccontextmanager
    async def begin_nested(self):
        snapshot = list(self.pending)
        try:
            yield self
        except BaseException:
            self.pending = snapshot
            raise


class _ReconcileFakeRepo:
    def __init__(self, txs: dict[str, Any]) -> None:
        self.session = _TrackingSession()
        self._txs = txs

    async def get_transaction_by_reference(self, ref_code: str) -> Any:
        return self._txs.get(ref_code)

    async def rollback(self) -> None:
        await self.session.rollback()


@pytest.mark.asyncio
async def test_r3_reconcile_commits_each_transaction_so_later_error_does_not_rollback_earlier_pro() -> None:
    """R-3: Failure on User B in reconciliation must NOT roll back User A's Pro activation."""
    tx_a = SimpleNamespace(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        reference_code="EDUAAAA1111",
        amount_vnd=99000,
        status="pending",
        provider_payload=None,
        sepay_transaction_id=None,
    )
    tx_b = SimpleNamespace(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        reference_code="EDUBBBB2222",
        amount_vnd=99000,
        status="pending",
        provider_payload=None,
        sepay_transaction_id=None,
    )
    repo = _ReconcileFakeRepo({"EDUAAAA1111": tx_a, "EDUBBBB2222": tx_b})

    svc = PaymentService(
        payment_repo=repo,  # type: ignore[arg-type]
        settings_obj=Settings(
            app_env="test",
            payments_enabled=True,
            sepay_api_token="valid-api-v2-token",
            sepay_api_key="test-key",
            sepay_webhook_secret="",
        ),
    )

    api_rows = [
        {"id": "101", "amount_in": 99000, "transaction_content": "Thanh toan EDUAAAA1111"},
        {"id": "102", "amount_in": 99000, "transaction_content": "Thanh toan EDUBBBB2222"},
    ]

    async def _fake_process_webhook(*, payload: dict[str, Any], _skip_auth: bool = False) -> WebhookProcessResult:
        if payload["id"] == "api_v2:101":
            repo.session.pending.append("user_a_pro_activated")
            return WebhookProcessResult(
                success=True,
                processed=True,
                status="processed",
                outcome="success",
            )
        # Simulate Phase 1 DB failure / rollback on User B
        await repo.rollback()
        raise RuntimeError("Transient DB error on User B")

    with (
        patch.object(svc.payment_client, "fetch_transactions", new=AsyncMock(return_value=api_rows)),
        patch.object(svc, "process_sepay_webhook", side_effect=_fake_process_webhook),
    ):
        summary = await svc.reconcile_sepay_transactions(lookback_hours=24)

    assert "user_a_pro_activated" in repo.session.committed, (
        "User A's Pro activation was rolled back by User B's failure!"
    )
    assert repo.session.commit_count >= 1
    assert summary["activated"] == 1
    assert summary["matched"] == 2

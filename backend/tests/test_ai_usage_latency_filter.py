"""TDD reproduction test for Mục 3: average_latency_ms excludes failed/timeout requests."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.models.ai_usage import AIUsageLog
from app.repositories.ai_usage_repo import AIUsageRepository


class _AsyncSessionShim:
    """Thin async adapter over sync SQLAlchemy Session so real Select statements run on sqlite3."""

    def __init__(self, sync_session: Session) -> None:
        self._sync = sync_session

    async def execute(self, stmt):
        return self._sync.execute(stmt)


@pytest.mark.asyncio
async def test_average_latency_ms_only_counts_success_requests() -> None:
    """Failed/timeout rows must NOT skew overall or per-feature average_latency_ms."""
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE ai_usage_logs (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    conversation_id TEXT NULL,
                    message_id TEXT NULL,
                    feature TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    prompt_tokens INTEGER NOT NULL,
                    completion_tokens INTEGER NOT NULL,
                    total_tokens INTEGER NOT NULL,
                    estimated_cost NUMERIC NOT NULL,
                    latency_ms INTEGER NULL,
                    request_status TEXT NOT NULL,
                    error_message TEXT NULL,
                    confidence_score REAL NULL,
                    confidence_level TEXT NULL,
                    confidence_breakdown TEXT NULL,
                    provider_used TEXT NULL,
                    fallback_reason TEXT NULL,
                    created_at TIMESTAMP NOT NULL
                )
                """
            )
        )

    now = datetime.now(UTC)
    uid = uuid.uuid4()

    with Session(engine) as sync_session:
        sync_session.add_all(
            [
                AIUsageLog(
                    id=uuid.uuid4(),
                    user_id=uid,
                    feature="chat",
                    provider="deepseek",
                    model_name="deepseek-flash",
                    prompt_tokens=100,
                    completion_tokens=50,
                    total_tokens=150,
                    estimated_cost=Decimal("0.001"),
                    latency_ms=1000,
                    request_status="success",
                    created_at=now - timedelta(minutes=10),
                ),
                AIUsageLog(
                    id=uuid.uuid4(),
                    user_id=uid,
                    feature="chat",
                    provider="deepseek",
                    model_name="deepseek-flash",
                    prompt_tokens=200,
                    completion_tokens=100,
                    total_tokens=300,
                    estimated_cost=Decimal("0.002"),
                    latency_ms=2000,
                    request_status="success",
                    created_at=now - timedelta(minutes=8),
                ),
                AIUsageLog(
                    id=uuid.uuid4(),
                    user_id=uid,
                    feature="chat",
                    provider="deepseek",
                    model_name="deepseek-flash",
                    prompt_tokens=0,
                    completion_tokens=0,
                    total_tokens=0,
                    estimated_cost=Decimal("0.0"),
                    latency_ms=60000,
                    request_status="failed",
                    created_at=now - timedelta(minutes=5),
                ),
                AIUsageLog(
                    id=uuid.uuid4(),
                    user_id=uid,
                    feature="chapter_summary_cache",
                    provider="google",
                    model_name="gemini-3.8-flash",
                    prompt_tokens=0,
                    completion_tokens=0,
                    total_tokens=0,
                    estimated_cost=Decimal("0.0"),
                    latency_ms=25000,
                    request_status="failed",
                    created_at=now - timedelta(minutes=3),
                ),
            ]
        )
        sync_session.commit()

        repo = AIUsageRepository(_AsyncSessionShim(sync_session))  # type: ignore[arg-type]
        result = await repo.get_system_analytics(
            start_time=now - timedelta(hours=1),
            end_time=now + timedelta(minutes=1),
        )

    engine.dispose()

    assert result.total_requests == 4
    # Only the 2 'success' rows (1000 ms, 2000 ms) contribute to latency average -> 1500.0
    assert result.average_latency_ms == pytest.approx(1500.0, abs=0.01)

    by_feat = {item.feature: item for item in result.by_feature}
    assert by_feat["chat"].total_requests == 3
    assert by_feat["chat"].average_latency_ms == pytest.approx(1500.0, abs=0.01)
    assert by_feat["chapter_summary_cache"].total_requests == 1
    assert by_feat["chapter_summary_cache"].average_latency_ms == pytest.approx(0.0, abs=0.01)

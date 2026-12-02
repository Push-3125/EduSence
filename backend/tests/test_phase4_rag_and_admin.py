"""Tests for Hybrid BM25+Vector RRF search, 80% quota warning hook, Progress alerts, Consent, and Admin ops."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.admin_service import AdminActionError, AdminSystemService, AdminUserService
from app.services.retrieval_service import RetrievalService
from app.services.token_budget_service import TokenBudgetService


@pytest.mark.asyncio
async def test_hybrid_bm25_vector_rrf_combines_ranked_results() -> None:
    """When HYBRID_BM25_ENABLED=True, RetrievalService fuses vector + lexical hits via RRF."""
    user_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    c1 = SimpleNamespace(
        id=uuid.uuid4(),
        document_id=doc_id,
        chunk_index=0,
        page_number=1,
        content="Dynamic programming optimal substructure",
        document=SimpleNamespace(title="Algorithms"),
    )
    c2 = SimpleNamespace(
        id=uuid.uuid4(),
        document_id=doc_id,
        chunk_index=1,
        page_number=2,
        content="Binary search tree balancing",
        document=SimpleNamespace(title="Algorithms"),
    )

    chunk_repo = MagicMock()
    chunk_repo.search_similar_chunks = AsyncMock(return_value=[(c2, 0.82), (c1, 0.78)])
    chunk_repo.search_lexical_chunks = AsyncMock(return_value=[(c1, 0.91)])

    embed_adapter = MagicMock()
    embed_adapter.aembed_query = AsyncMock(return_value=[0.1, 0.2, 0.3])

    svc = RetrievalService(chunk_repo=chunk_repo, embedding_adapter=embed_adapter)
    result = await svc.retrieve_context(
        user_id=user_id,
        query="dynamic programming",
        top_k=2,
        min_similarity=0.5,
    )

    assert result.has_relevant_context is True
    assert len(result.chunks) == 2
    # c1 appears in both vector and lexical lists -> higher RRF score than c2
    assert result.chunks[0].chunk_id == c1.id


@pytest.mark.asyncio
async def test_token_budget_80_percent_triggers_quota_warning_notification() -> None:
    """Reaching >= 80% daily token usage invokes NotificationService.notify_ai_quota_warning."""
    user_id = uuid.uuid4()
    svc = TokenBudgetService(redis_client=None)
    mock_notif = MagicMock()
    mock_notif.notify_ai_quota_warning = AsyncMock(return_value=SimpleNamespace(id=uuid.uuid4()))
    svc.notification_service = mock_notif  # type: ignore[attr-defined]

    # Below 80% -> no warning
    await svc._maybe_emit_quota_warning(user_id=user_id, used=7900, limit=10000)
    mock_notif.notify_ai_quota_warning.assert_not_awaited()

    # At 80% -> warning emitted
    await svc._maybe_emit_quota_warning(user_id=user_id, used=8000, limit=10000)
    mock_notif.notify_ai_quota_warning.assert_awaited_once_with(
        user_id=user_id, used=8000, limit=10000
    )


@pytest.mark.asyncio
async def test_admin_cannot_self_delete_and_can_retry_failed_job() -> None:
    """AdminUserService forbids self-delete; AdminSystemService retries failed jobs."""
    admin_id = uuid.uuid4()
    admin_user = SimpleNamespace(id=admin_id)
    user_svc = AdminUserService(
        user_repo=MagicMock(),
        audit_repo=MagicMock(),
        payment_repo=MagicMock(),
    )
    with pytest.raises(AdminActionError, match="cannot delete their own account"):
        await user_svc.delete_student(admin_user=admin_user, student_id=admin_id)

    job_id = uuid.uuid4()
    failed_job = SimpleNamespace(
        id=job_id,
        user_id=uuid.uuid4(),
        job_type="question_generation",
        status="failed",
    )
    job_repo = MagicMock()
    job_repo.get_job_by_id = AsyncMock(return_value=failed_job)
    job_repo.update_job_status = AsyncMock(return_value=failed_job)
    payment_repo = MagicMock()
    payment_repo.get_admin_payment_reconciliation_stats = AsyncMock(
        return_value={"days": 30, "total_revenue_vnd": 198000, "completed_transactions": 2}
    )

    sys_svc = AdminSystemService(
        document_repo=MagicMock(),
        chunk_repo=MagicMock(),
        job_repo=job_repo,
        user_repo=MagicMock(),
        payment_repo=payment_repo,
    )
    retried = await sys_svc.retry_failed_job(job_id)
    assert retried["status"] == "queued"
    assert retried["job_id"] == str(job_id)

    pay_report = await sys_svc.get_payments_report(days=30)
    assert pay_report["total_revenue_vnd"] == 198000

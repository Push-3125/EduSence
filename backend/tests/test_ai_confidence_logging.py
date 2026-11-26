"""Comprehensive unit, service, and API authorization tests for AI Confidence Logging.

Covers all 4 core AI flows and RAG retrieval gates:
1. RAG Chat (`rag`):
   - `retrieval_score < 0.35`: Refuses hallucination without calling Gemini LLM (`0` LLM calls).
   - `0.35 <= retrieval_score <= 0.49`: Answers with `low_confidence_warning=True`, `confidence_level='low'`,
     and verbatim source passage citations.
   - `retrieval_score >= 0.75` + high grounding: Classifies `confidence_level='high'`.
2. Essay / Short-Answer Grading (`grading`):
   - Computes Dense Embedding confidence and persists to `practice_answer_results` + `ai_usage_logs`.
3. Chapter / Progress Summarization (`summary` / `chapter_summary_cache`):
   - Computes Dense Embedding confidence and persists to `course_chapters`, `document_summaries`, + `ai_usage_logs`.
4. Question Generation (`questions`):
   - Computes Dense Embedding confidence and persists to `question_banks` + `ai_usage_logs`.
5. Authorization & RBAC:
   - Student cannot access `/api/v1/admin/ai/logs` (403 Forbidden) or another student's conversation (404).
"""

from __future__ import annotations

import contextlib
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.v1.admin.quotas import get_admin_ai_service
from app.core.security import get_current_active_user
from app.main import app
from app.providers.gemini_adapter import GeminiResponse
from app.providers.usage_logger import AIUsageLogger
from app.services.admin_service import PaginatedTelemetryLogsDTO, TelemetryLogItemDTO
from app.services.auth_service import UserDTO
from app.services.chat_service import ChatService, ConversationNotFoundError
from app.services.confidence_service import (
    ConfidenceService,
    classify_confidence_level,
    combine_confidence_scores,
    compute_grounding_score_from_vectors,
    compute_retrieval_score,
    evaluate_rag_retrieval_gate,
)
from app.services.grading_service import AnswerSubmissionDTO, EssayGradingResult, GradingService, RubricCriterionGrade
from app.services.grounding_checker import FALLBACK_NO_INFO_TEXT, GroundingChecker
from app.services.question_generation_service import (
    GeneratedQuestionItem,
    GeneratedQuestionSet,
    QuestionGenerationService,
)
from app.services.retrieval_service import RetrievalResult, RetrievedChunk
from app.services.sanitizer import PromptSanitizer
from app.services.summary_service import SummaryService


def _unit_vec(primary_dim: int, secondary_dim: int = 1, primary_weight: float = 1.0, secondary_weight: float = 0.0) -> list[float]:
    vec = [0.0] * 768
    vec[primary_dim] = primary_weight
    vec[secondary_dim] = secondary_weight
    return vec


class DeterministicEmbeddingAdapter:
    """Deterministic offline 768-d embedding mock with controllable vector alignment."""

    model_name = "models/gemini-embedding-001"

    def __init__(self, aligned_vec: list[float] | None = None) -> None:
        self.aligned_vec = aligned_vec or _unit_vec(0, 1, 0.98, 0.20)
        self.batch_calls: list[list[str]] = []

    async def aembed_text(self, text: str) -> list[float]:
        return list(self.aligned_vec)

    async def aembed_batch(self, texts: list[str]) -> list[list[float]]:
        self.batch_calls.append(list(texts))
        return [list(self.aligned_vec) for _ in texts]


class RecordingUsageRepo:
    """In-memory AIUsageRepository recording persisted telemetry rows."""

    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    async def create_log(self, **kwargs: Any) -> Any:
        row = {"id": uuid.uuid4(), "created_at": datetime.now(UTC), **kwargs}
        self.rows.append(row)
        return SimpleNamespace(**row)


class FakeQuotaService:
    @contextlib.asynccontextmanager
    async def reserve(self, *args: Any, **kwargs: Any):
        yield


class InMemoryChatRepo:
    def __init__(self, owner_id: uuid.UUID, conv_id: uuid.UUID, course_id: uuid.UUID) -> None:
        self.conv = SimpleNamespace(
            id=conv_id,
            user_id=owner_id,
            course_id=course_id,
            title="Hội thoại kiểm thử",
            conversation_type="rag",
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
            messages=[],
        )
        self.messages: list[Any] = []

    async def get_conversation(self, user_id: uuid.UUID, conversation_id: uuid.UUID) -> Any:
        if user_id == self.conv.user_id and conversation_id == self.conv.id:
            return self.conv
        return None

    async def get_messages(self, user_id: uuid.UUID, conversation_id: uuid.UUID, limit: int = 100) -> list[Any]:
        if user_id != self.conv.user_id or conversation_id != self.conv.id:
            return []
        return list(self.messages[-limit:])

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
        confidence_breakdown: dict[str, Any] | None = None,
    ) -> Any:
        msg = SimpleNamespace(
            id=uuid.uuid4(),
            conversation_id=conversation_id,
            role=role,
            content=content,
            model_name=model_name,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            latency_ms=latency_ms,
            confidence_score=confidence_score,
            confidence_level=confidence_level,
            confidence_breakdown=confidence_breakdown,
            created_at=datetime.now(UTC),
        )
        self.messages.append(msg)
        self.conv.messages.append(msg)
        return msg

    async def update_conversation_title(self, **kwargs: Any) -> Any:
        return self.conv


class InMemoryCitationRepo:
    def __init__(self) -> None:
        self.saved: dict[uuid.UUID, list[dict[str, Any]]] = {}

    async def create_citations(self, message_id: uuid.UUID, citations_data: list[dict[str, Any]]) -> list[Any]:
        self.saved[message_id] = list(citations_data)
        return citations_data


# ---------------------------------------------------------------------------
# 1. Pure Dense-Embedding Formula & Threshold Tests
# ---------------------------------------------------------------------------


def test_confidence_thresholds_and_rag_gate_boundaries() -> None:
    assert classify_confidence_level(0.75) == "high"
    assert classify_confidence_level(0.91) == "high"
    assert classify_confidence_level(0.7499) == "medium"
    assert classify_confidence_level(0.50) == "medium"
    assert classify_confidence_level(0.4999) == "low"
    assert classify_confidence_level(0.0) == "low"

    assert evaluate_rag_retrieval_gate(0.0) == "refuse"
    assert evaluate_rag_retrieval_gate(0.3499) == "refuse"
    assert evaluate_rag_retrieval_gate(0.35) == "warn_low_confidence"
    assert evaluate_rag_retrieval_gate(0.49) == "warn_low_confidence"
    assert evaluate_rag_retrieval_gate(0.50) == "pass"

    ret_score, ret_detail = compute_retrieval_score([0.42, 0.40, 0.38])
    assert ret_score == 0.41
    assert ret_detail["retrieved_chunk_count"] == 3

    v_src = [_unit_vec(0, 1, 1.0, 0.0)]
    v_claims = [_unit_vec(0, 1, 1.0, 0.0), _unit_vec(0, 1, 0.8, 0.6)]
    gnd_score, gnd_detail = compute_grounding_score_from_vectors(v_claims, v_src)
    assert 0.85 <= gnd_score <= 0.95
    assert gnd_detail["claim_count"] == 2

    # Weak retrieval (< 0.50) caps final RAG confidence below 0.50 ('low')
    capped = combine_confidence_scores(0.42, 0.90, apply_weak_retrieval_ceiling=True)
    assert capped == 0.42
    assert classify_confidence_level(capped) == "low"


# ---------------------------------------------------------------------------
# 2. RAG Chat Gate 1 (< 0.35), Gate 2 (0.35..0.49), High (>= 0.75), Tenant Isolation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_rag_chat_refusal_gate_below_035_never_calls_llm() -> None:
    owner_id = uuid.uuid4()
    other_student_id = uuid.uuid4()
    conv_id = uuid.uuid4()
    course_id = uuid.uuid4()

    chat_repo = InMemoryChatRepo(owner_id, conv_id, course_id)
    usage_repo = RecordingUsageRepo()
    usage_logger = AIUsageLogger(repository=usage_repo)  # type: ignore[arg-type]
    emb_adapter = DeterministicEmbeddingAdapter()

    weak_chunk = RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_title="GiaoTrinhHDH.pdf",
        chunk_index=0,
        page_number=12,
        content="Khái niệm tiến trình và luồng thực thi trong hệ điều hành.",
        similarity_score=0.22,
        embedding=_unit_vec(2, 3, 1.0, 0.0),
    )
    retrieval_service = MagicMock()
    retrieval_service.embedding_adapter = emb_adapter
    retrieval_service.retrieve_context = AsyncMock(
        return_value=RetrievalResult(
            chunks=[weak_chunk],
            query="Cách cấu hình BGP trên Cisco IOS?",
            total_found=1,
            has_relevant_context=True,
            formatted_context="[Document: GiaoTrinhHDH.pdf, Slide/Trang 12] Khái niệm tiến trình.",
        )
    )

    gemini_adapter = MagicMock()
    gemini_adapter.agenerate_text = AsyncMock()

    course_repo = MagicMock()
    course_repo.get_by_id_and_user = AsyncMock(return_value=SimpleNamespace(id=course_id, user_id=owner_id))

    chat_service = ChatService(
        chat_repo=chat_repo,  # type: ignore[arg-type]
        gemini_adapter=gemini_adapter,
        quota_service=FakeQuotaService(),  # type: ignore[arg-type]
        usage_logger=usage_logger,
        retrieval_service=retrieval_service,
        sanitizer=PromptSanitizer(),
        grounding_checker=GroundingChecker(citation_repo=InMemoryCitationRepo()),  # type: ignore[arg-type]
        course_repo=course_repo,
        confidence_service=ConfidenceService(embedding_adapter=emb_adapter),  # type: ignore[arg-type]
    )

    res = await chat_service.send_message(
        user_id=owner_id,
        conversation_id=conv_id,
        content="Cách cấu hình BGP trên Cisco IOS?",
    )

    # Gate 1: LLM must NOT be called
    assert gemini_adapter.agenerate_text.await_count == 0
    assert res.message.content == FALLBACK_NO_INFO_TEXT
    assert res.refused_due_to_low_retrieval is True
    assert res.low_confidence_warning is True
    assert res.confidence_level == "low"
    assert res.confidence_score == pytest.approx(0.22, abs=1e-4)
    assert res.confidence_breakdown is not None
    assert res.confidence_breakdown["rag_gate"]["action"] == "refuse"
    assert res.confidence_breakdown["rag_gate"]["llm_called"] is False

    # Persisted on both ai_messages and ai_usage_logs
    saved_assistant = chat_repo.messages[-1]
    assert saved_assistant.confidence_level == "low"
    assert saved_assistant.confidence_score == pytest.approx(0.22, abs=1e-4)

    assert len(usage_repo.rows) == 1
    assert usage_repo.rows[0]["feature"] == "rag"
    assert usage_repo.rows[0]["request_status"] == "refused_low_retrieval"
    assert usage_repo.rows[0]["confidence_level"] == "low"

    # Tenant isolation: another student cannot read owner's conversation
    with pytest.raises(ConversationNotFoundError):
        await chat_service.get_conversation(user_id=other_student_id, conversation_id=conv_id)


@pytest.mark.asyncio
async def test_rag_chat_warning_gate_035_to_049_and_high_confidence() -> None:
    owner_id = uuid.uuid4()
    conv_id = uuid.uuid4()
    course_id = uuid.uuid4()

    chat_repo = InMemoryChatRepo(owner_id, conv_id, course_id)
    usage_repo = RecordingUsageRepo()
    usage_logger = AIUsageLogger(repository=usage_repo)  # type: ignore[arg-type]
    shared_vec = _unit_vec(0, 1, 0.96, 0.28)
    emb_adapter = DeterministicEmbeddingAdapter(aligned_vec=shared_vec)
    citation_repo = InMemoryCitationRepo()

    # Band 0.35 <= retrieval_score <= 0.49
    borderline_chunk = RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_title="GiaoTrinhHDH.pdf",
        chunk_index=2,
        page_number=42,
        content="Bảng trang nghịch đảo lưu đúng một mục cho mỗi khung trang vật lý trong bộ nhớ chính.",
        similarity_score=0.42,
        embedding=shared_vec,
    )
    retrieval_service = MagicMock()
    retrieval_service.embedding_adapter = emb_adapter
    retrieval_service.retrieve_context = AsyncMock(
        return_value=RetrievalResult(
            chunks=[borderline_chunk],
            query="Bảng trang nghịch đảo trong Linux?",
            total_found=1,
            has_relevant_context=True,
            formatted_context="[Document: GiaoTrinhHDH.pdf, Slide/Trang 42] Bảng trang nghịch đảo...",
        )
    )

    gemini_adapter = MagicMock()
    gemini_adapter.agenerate_text = AsyncMock(
        return_value=GeminiResponse(
            text="Giáo trình nêu bảng trang nghịch đảo giữ một mục cho mỗi khung trang vật lý.",
            model="gemini-2.5-flash",
            prompt_tokens=120,
            completion_tokens=28,
            total_tokens=148,
        )
    )
    course_repo = MagicMock()
    course_repo.get_by_id_and_user = AsyncMock(return_value=SimpleNamespace(id=course_id, user_id=owner_id))

    chat_service = ChatService(
        chat_repo=chat_repo,  # type: ignore[arg-type]
        gemini_adapter=gemini_adapter,
        quota_service=FakeQuotaService(),  # type: ignore[arg-type]
        usage_logger=usage_logger,
        retrieval_service=retrieval_service,
        sanitizer=PromptSanitizer(),
        grounding_checker=GroundingChecker(citation_repo=citation_repo),  # type: ignore[arg-type]
        course_repo=course_repo,
        confidence_service=ConfidenceService(embedding_adapter=emb_adapter),  # type: ignore[arg-type]
    )

    warn_res = await chat_service.send_message(
        user_id=owner_id,
        conversation_id=conv_id,
        content="Bảng trang nghịch đảo trong Linux?",
    )

    assert gemini_adapter.agenerate_text.await_count == 1
    assert warn_res.refused_due_to_low_retrieval is False
    assert warn_res.low_confidence_warning is True
    assert warn_res.confidence_level == "low"
    assert warn_res.confidence_score is not None and warn_res.confidence_score < 0.50
    # Must include verbatim passage quote for student cross-check
    assert len(warn_res.citations) >= 1
    assert warn_res.citations[0].excerpt is not None
    assert "khung trang vật lý" in warn_res.citations[0].excerpt

    # Now test high confidence (>= 0.75)
    strong_chunk = RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_title="GiaoTrinhHDH.pdf",
        chunk_index=5,
        page_number=88,
        content="Bốn điều kiện Coffman dẫn tới Deadlock gồm Loại trừ tương hỗ, Giữ và chờ, Không trưng dụng, Chờ vòng tròn.",
        similarity_score=0.88,
        embedding=shared_vec,
    )
    retrieval_service.retrieve_context = AsyncMock(
        return_value=RetrievalResult(
            chunks=[strong_chunk],
            query="Nêu 4 điều kiện Deadlock?",
            total_found=1,
            has_relevant_context=True,
            formatted_context="[Document: GiaoTrinhHDH.pdf, Slide/Trang 88] Bốn điều kiện Coffman...",
        )
    )
    gemini_adapter.agenerate_text = AsyncMock(
        return_value=GeminiResponse(
            text="Bốn điều kiện Coffman gây Deadlock là Loại trừ tương hỗ, Giữ và chờ, Không trưng dụng và Chờ vòng tròn [1].",
            model="gemini-2.5-flash",
            prompt_tokens=140,
            completion_tokens=32,
            total_tokens=172,
        )
    )

    high_res = await chat_service.send_message(
        user_id=owner_id,
        conversation_id=conv_id,
        content="Nêu 4 điều kiện Deadlock?",
    )
    assert high_res.confidence_level == "high"
    assert high_res.confidence_score is not None and high_res.confidence_score >= 0.75
    assert high_res.low_confidence_warning is False


# ---------------------------------------------------------------------------
# 3. Grading, Progress Summary, and Question Generation Confidence Logging
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_grading_summary_and_question_generation_log_confidence() -> None:
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    chapter_id = uuid.uuid4()

    shared_vec = _unit_vec(0, 1, 0.95, 0.31)
    emb_adapter = DeterministicEmbeddingAdapter(aligned_vec=shared_vec)
    conf_service = ConfidenceService(embedding_adapter=emb_adapter)  # type: ignore[arg-type]
    usage_repo = RecordingUsageRepo()
    usage_logger = AIUsageLogger(repository=usage_repo)  # type: ignore[arg-type]

    # --- A. Essay Grading Flow ---
    q_essay_id = uuid.uuid4()
    q_mcq_id = uuid.uuid4()
    q_essay = SimpleNamespace(
        id=q_essay_id,
        question_bank_id=uuid.uuid4(),
        course_id=course_id,
        chapter_id=chapter_id,
        question_type="essay",
        content="Giải thích điều kiện xảy ra Deadlock?",
        options=None,
        correct_answer="Gồm 4 điều kiện: Loại trừ tương hỗ, Giữ và chờ, Không trưng dụng, Chờ vòng tròn.",
        explanation="Theo Coffman (1971).",
        citation_metadata=None,
    )
    q_mcq = SimpleNamespace(
        id=q_mcq_id,
        question_bank_id=q_essay.question_bank_id,
        course_id=course_id,
        chapter_id=chapter_id,
        question_type="multiple_choice",
        content="Câu trắc nghiệm?",
        options=["Đúng", "Sai A", "Sai B", "Sai C"],
        correct_answer="Đúng",
        explanation="Giải thích ngắn.",
        citation_metadata=None,
    )
    attempt_id = uuid.uuid4()
    attempt_obj = SimpleNamespace(
        id=attempt_id,
        user_id=user_id,
        question_bank_id=q_essay.question_bank_id,
        status="in_progress",
        total_score=None,
        max_score=10.0,
        started_at=datetime.now(UTC),
        submitted_at=None,
        graded_at=None,
        results=[],
        files=[],
        bank=SimpleNamespace(
            id=q_essay.question_bank_id,
            name="Đề kiểm tra",
            chapter_name="Chương 4: Deadlock",
            course_id=course_id,
            document_id=doc_id,
            questions=[q_mcq, q_essay],
            effective_questions=[q_mcq, q_essay],
        ),
    )

    saved_results: list[dict[str, Any]] = []

    async def _save_answer_results(attempt_id: uuid.UUID, results_data: list[dict[str, Any]], total_score: float | None, status: str = "graded") -> Any:
        saved_results.extend(results_data)
        attempt_obj.status = status
        attempt_obj.total_score = total_score
        attempt_obj.results = [
            SimpleNamespace(
                id=uuid.uuid4(),
                attempt_id=attempt_id,
                question=q_mcq if r["question_id"] == q_mcq_id else q_essay,
                graded_at=datetime.now(UTC),
                **r,
            )
            for r in results_data
        ]
        return attempt_obj

    practice_repo = MagicMock()
    practice_repo.get_attempt = AsyncMock(return_value=attempt_obj)
    practice_repo.list_attempt_files = AsyncMock(return_value=[])
    practice_repo.save_answer_results = AsyncMock(side_effect=_save_answer_results)

    grading_gemini = MagicMock()
    grading_gemini.model = "gemini-2.5-flash"
    grading_gemini.agenerate_structured = AsyncMock(
        return_value=EssayGradingResult(
            score=4.5,
            max_score=5.0,
            feedback="Sinh viên nêu đúng 4 điều kiện Coffman.",
            rationale="Bám sát giáo trình chương Deadlock.",
            rubric_breakdown=[
                RubricCriterionGrade(
                    criterion_name="Độ chính xác",
                    max_points=5.0,
                    awarded_points=4.5,
                    comment="Đầy đủ các ý cốt lõi.",
                )
            ],
        )
    )
    jev_disabled = MagicMock()
    jev_disabled.is_configured = MagicMock(return_value=False)
    grading_retrieval = MagicMock()
    grading_retrieval.retrieve_context = AsyncMock(
        return_value=RetrievalResult(
            chunks=[
                RetrievedChunk(
                    chunk_id=uuid.uuid4(),
                    document_id=doc_id,
                    document_title="HDH.pdf",
                    chunk_index=0,
                    page_number=10,
                    content="Bốn điều kiện Coffman gây Deadlock.",
                    similarity_score=0.86,
                    embedding=shared_vec,
                )
            ],
            query="Deadlock",
            total_found=1,
            has_relevant_context=True,
            formatted_context="[Document: HDH.pdf] Bốn điều kiện Coffman.",
        )
    )

    grading_service = GradingService(
        practice_repo=practice_repo,
        question_repo=MagicMock(),
        gemini_adapter=grading_gemini,
        quota_service=FakeQuotaService(),  # type: ignore[arg-type]
        usage_logger=usage_logger,
        sanitizer=PromptSanitizer(),
        jev_adapter=jev_disabled,
        retrieval_service=grading_retrieval,
        confidence_service=conf_service,
    )

    graded_dto = await grading_service.grade_attempt(
        user_id=user_id,
        attempt_id=attempt_id,
        answers=[
            AnswerSubmissionDTO(question_id=q_mcq_id, answer_text="Đúng"),
            AnswerSubmissionDTO(question_id=q_essay_id, answer_text="4 điều kiện Coffman gây Deadlock."),
        ],
        force_sync=True,
    )
    mcq_res = next(r for r in graded_dto.results if r.question_id == q_mcq_id)
    essay_res = next(r for r in graded_dto.results if r.question_id == q_essay_id)
    assert mcq_res.confidence_score is None
    assert essay_res.confidence_score is not None and essay_res.confidence_score >= 0.75
    assert essay_res.confidence_level == "high"
    assert essay_res.confidence_breakdown is not None
    assert essay_res.confidence_breakdown["flow"] == "essay_grading"

    # --- B. Chapter / Progress Summarization Flow ---
    chapter_obj = SimpleNamespace(
        id=chapter_id,
        course_id=course_id,
        user_id=user_id,
        source_document_id=doc_id,
        chapter_index=1,
        title="Chương 1: Tổng quan Hệ điều hành",
        short_description="",
        detailed_summary="",
        is_edited=False,
        status="pending",
        start_chunk_index=0,
        end_chunk_index=1,
    )
    doc_obj = SimpleNamespace(id=doc_id, user_id=user_id, course_id=course_id, title="HDH.pdf", status="embedded")
    chunk_obj = SimpleNamespace(
        id=uuid.uuid4(),
        document_id=doc_id,
        chapter_id=chapter_id,
        chunk_index=0,
        page_number=1,
        content="Hệ điều hành quản lý tiến trình, bộ nhớ và thiết bị vào ra.",
        embedding=shared_vec,
    )

    summary_repo = MagicMock()
    summary_repo.get_by_scope_key = AsyncMock(return_value=None)
    summary_repo.upsert_scoped_summary = AsyncMock(
        side_effect=lambda **kw: SimpleNamespace(
            id=uuid.uuid4(),
            summary_type="detailed",
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
            **kw,
        )
    )
    chapter_repo = MagicMock()
    chapter_repo.get_by_id = AsyncMock(return_value=chapter_obj)
    chapter_repo.update = AsyncMock(side_effect=lambda ch, **kw: [setattr(ch, k, v) for k, v in kw.items()] and ch)

    chunk_repo = MagicMock()
    chunk_repo.get_text_chunks_by_chapter = AsyncMock(return_value=[chunk_obj])
    chunk_repo.get_text_chunks_by_document = AsyncMock(return_value=[chunk_obj])

    doc_repo = MagicMock()
    doc_repo.get_by_id_and_user = AsyncMock(return_value=doc_obj)

    sum_gemini = MagicMock()
    sum_gemini.agenerate_text = AsyncMock(
        return_value=GeminiResponse(
            text="## 1. Mục tiêu\nHệ điều hành quản lý tài nguyên phần cứng và tiến trình.",
            model="gemini-2.5-flash",
            prompt_tokens=90,
            completion_tokens=30,
            total_tokens=120,
        )
    )

    summary_service = SummaryService(
        summary_repo=summary_repo,
        document_repo=doc_repo,
        chunk_repo=chunk_repo,
        job_repo=MagicMock(),
        gemini_adapter=sum_gemini,
        usage_logger=usage_logger,
        quota_service=FakeQuotaService(),  # type: ignore[arg-type]
        sanitizer=PromptSanitizer(),
        chapter_repo=chapter_repo,
        confidence_service=conf_service,
    )
    sum_dto = await summary_service.generate_summary(
        user_id=user_id,
        document_id=doc_id,
        scope_mode="chapter_current",
        chapter_id=chapter_id,
    )
    assert sum_dto.confidence_score is not None and sum_dto.confidence_score >= 0.75
    assert sum_dto.confidence_level == "high"
    assert sum_dto.confidence_breakdown is not None
    assert sum_dto.confidence_breakdown["flow"] == "chapter_summary"

    # --- C. Question Generation Flow ---
    bank_obj = SimpleNamespace(
        id=uuid.uuid4(),
        user_id=user_id,
        course_id=course_id,
        document_id=doc_id,
        name="Bộ đề Chương 1",
        description="Mô tả",
        bank_type="document",
        preset_type=None,
        chapter_index=1,
        chapter_name="Chương 1",
        status="ACTIVE",
        question_count=1,
        source_type="document",
        confidence_score=None,
        confidence_level=None,
        confidence_breakdown=None,
        questions=[],
        effective_questions=[],
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    q_repo = MagicMock()
    q_repo.create_bank = AsyncMock(return_value=bank_obj)
    q_repo.add_questions = AsyncMock(return_value=[])
    q_repo.get_bank = AsyncMock(return_value=bank_obj)
    q_repo.update_bank_fields = AsyncMock(return_value=bank_obj)

    q_gemini = MagicMock()
    q_gemini.model = "gemini-2.5-flash"
    q_gemini.agenerate_structured = AsyncMock(
        return_value=GeneratedQuestionSet(
            bank_name="Bộ đề Chương 1",
            description="Ôn tập chương 1",
            questions=[
                GeneratedQuestionItem(
                    question_type="multiple_choice",
                    content="Chức năng cốt lõi của hệ điều hành là gì?",
                    options=[
                        "Quản lý tiến trình, bộ nhớ và thiết bị vào ra",
                        "Thiết kế mạch điện tử",
                        "Soạn thảo văn bản hành chính",
                        "Lắp ráp phần cứng máy in",
                    ],
                    correct_answer="Quản lý tiến trình, bộ nhớ và thiết bị vào ra",
                    explanation="Hệ điều hành điều phối tài nguyên phần cứng.",
                    difficulty="medium",
                )
            ],
        )
    )
    q_service = QuestionGenerationService(
        question_repo=q_repo,
        document_repo=doc_repo,
        chunk_repo=chunk_repo,
        gemini_adapter=q_gemini,
        usage_logger=usage_logger,
        quota_service=FakeQuotaService(),  # type: ignore[arg-type]
        sanitizer=PromptSanitizer(),
        embedding_adapter=emb_adapter,  # type: ignore[arg-type]
        confidence_service=conf_service,
    )
    q_bank_dto = await q_service.generate_questions_from_document(
        user_id=user_id,
        document_id=doc_id,
        num_questions=1,
        question_type="multiple_choice",
    )
    assert q_bank_dto.confidence_score is not None and q_bank_dto.confidence_score >= 0.75
    assert q_bank_dto.confidence_level == "high"
    assert q_bank_dto.confidence_breakdown is not None
    assert q_bank_dto.confidence_breakdown["flow"] == "question_generation"

    logged_features = [r["feature"] for r in usage_repo.rows]
    assert "grading" in logged_features
    assert "summary" in logged_features
    assert "questions" in logged_features
    assert all(r["confidence_score"] is not None for r in usage_repo.rows)


# ---------------------------------------------------------------------------
# 4. Admin Telemetry Endpoint Authorization & Confidence Filtering
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_admin_telemetry_logs_rbac_and_confidence_payload() -> None:
    student_user = UserDTO(
        id=uuid.uuid4(),
        email="student@edusense.edu.vn",
        full_name="Student User",
        role="student",
        current_plan_code="free",
        is_active=True,
        is_email_verified=True,
        created_at=datetime.now(UTC),
    )
    admin_user = UserDTO(
        id=uuid.uuid4(),
        email="admin@edusense.edu.vn",
        full_name="Admin User",
        role="admin",
        current_plan_code="pro",
        is_active=True,
        is_email_verified=True,
        created_at=datetime.now(UTC),
    )

    fake_admin_service = MagicMock()
    fake_admin_service.get_telemetry_logs = AsyncMock(
        return_value=PaginatedTelemetryLogsDTO(
            items=[
                TelemetryLogItemDTO(
                    id=uuid.uuid4(),
                    user_id=student_user.id,
                    conversation_id=None,
                    message_id=None,
                    feature="rag",
                    provider="google",
                    model_name="gemini-2.5-flash",
                    prompt_tokens=100,
                    completion_tokens=40,
                    total_tokens=140,
                    estimated_cost=0.0001,
                    latency_ms=320,
                    request_status="success",
                    error_message=None,
                    created_at=datetime.now(UTC),
                    confidence_score=0.84,
                    confidence_level="high",
                    confidence_breakdown={"retrieval_score": 0.82, "grounding_score": 0.86},
                )
            ],
            total_count=1,
            page=1,
            page_size=20,
            total_pages=1,
        )
    )

    app.dependency_overrides[get_admin_ai_service] = lambda: fake_admin_service
    try:
        # 1. Student must be rejected with 403 Forbidden
        app.dependency_overrides[get_current_active_user] = lambda: student_user
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            forbidden_resp = await ac.get("/api/v1/admin/ai/logs?confidence_level=high")
        assert forbidden_resp.status_code == 403

        # 2. Admin receives 200 OK with confidence fields and filter forwarded
        app.dependency_overrides[get_current_active_user] = lambda: admin_user
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            ok_resp = await ac.get("/api/v1/admin/ai/logs?confidence_level=high")
        assert ok_resp.status_code == 200
        body = ok_resp.json()
        assert body["data"][0]["confidence_score"] == 0.84
        assert body["data"][0]["confidence_level"] == "high"
        assert body["data"][0]["confidence_breakdown"]["retrieval_score"] == 0.82
        fake_admin_service.get_telemetry_logs.assert_awaited_once()
        assert fake_admin_service.get_telemetry_logs.await_args.kwargs["confidence_level"] == "high"
    finally:
        app.dependency_overrides.pop(get_current_active_user, None)
        app.dependency_overrides.pop(get_admin_ai_service, None)

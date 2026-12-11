"""TDD tests for P1 Item 3: Slim RAG prompt, compact chunk headers, 3-turn token history,
sync min_similarity with rag_chat_abstain_threshold, and SQL chapter_id filter."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.ai_types import ChatTurn, GeminiResponse, RetrievedChunk, count_tokens
from app.core.config import settings
from app.services.chat_orchestrator import (
    RAG_OUT_OF_SCOPE_MARKER,
    PrimaryRAGProvider,
    format_history_context,
)
from app.services.chat_service import ChatService
from app.services.retrieval_service import RetrievalResult, RetrievalService, format_context_block
from app.services.sanitizer import PromptSanitizer


def test_rag_system_instruction_is_concise_and_preserves_rules() -> None:
    inst = ChatService.RAG_SYSTEM_INSTRUCTION
    tok = count_tokens(inst)
    assert tok <= 420, f"RAG_SYSTEM_INSTRUCTION too large: {tok} tokens"
    assert RAG_OUT_OF_SCOPE_MARKER in inst
    assert "[1]" in inst and "[2]" in inst
    assert "$formula$" in inst or "$...$" in inst
    assert "$$formula$$" in inst or "$$...$$" in inst
    assert "\\(" in inst and "\\[" in inst
    assert "GFM" in inst or "bảng" in inst.lower()
    assert "bạn" in inst


def test_format_compact_rag_blocks_deduplicates_title_and_keeps_legacy_helper() -> None:
    from app.services.retrieval_service import format_compact_rag_blocks

    doc1 = uuid.uuid4()
    doc2 = uuid.uuid4()
    chunks = [
        RetrievedChunk(
            chunk_id=uuid.uuid4(),
            document_id=doc1,
            document_title="POS361_Bai_giang_TTHCM.docx",
            chunk_index=0,
            page_number=3,
            content="Nội dung đoạn 1.",
            similarity_score=0.85,
        ),
        RetrievedChunk(
            chunk_id=uuid.uuid4(),
            document_id=doc1,
            document_title="POS361_Bai_giang_TTHCM.docx",
            chunk_index=1,
            page_number=4,
            content="Nội dung đoạn 2.",
            similarity_score=0.82,
        ),
        RetrievedChunk(
            chunk_id=uuid.uuid4(),
            document_id=doc2,
            document_title="Tai_lieu_phu.pdf",
            chunk_index=0,
            page_number=None,
            content="Nội dung đoạn 3.",
            similarity_score=0.79,
        ),
    ]

    blocks = format_compact_rag_blocks(chunks)
    assert len(blocks) == 3
    assert blocks[0] == "[1] (POS361_Bai_giang_TTHCM.docx, tr.3) Nội dung đoạn 1."
    assert blocks[1] == "[2] (tr.4) Nội dung đoạn 2."
    assert blocks[2] == "[3] (Tai_lieu_phu.pdf) Nội dung đoạn 3."
    # Legacy helper must remain untouched for existing tests
    assert format_context_block(chunks[0]) == "[Document: POS361_Bai_giang_TTHCM.docx, Slide/Trang 3] Nội dung đoạn 1."


def test_format_history_context_max_3_turns_and_token_trim_oldest_first() -> None:
    long_history = [
        ChatTurn(role="user", content=f"Hỏi cũ nhất turn {i} " + ("nội dung dài " * 40))
        if i % 2 == 0
        else ChatTurn(role="assistant", content=f"Đáp án turn {i} " + ("giải thích chi tiết " * 40))
        for i in range(10)  # 5 turns = 10 messages
    ]
    long_history.append(ChatTurn(role="assistant", content="Câu trả lời mới nhất cần giữ lại."))

    formatted = format_history_context(long_history, max_turns=3, max_tokens=450)
    assert count_tokens(formatted) <= 450
    assert "Câu trả lời mới nhất cần giữ lại." in formatted
    # Oldest messages beyond last 3 turns (6 msgs) or over 450 tokens must be dropped
    assert "Hỏi cũ nhất turn 0" not in formatted
    assert len(formatted.splitlines()) <= 6


@pytest.mark.asyncio
async def test_primary_rag_provider_syncs_min_similarity_with_abstain_threshold_and_keeps_top_k_5() -> None:
    retrieval_svc = MagicMock()
    retrieval_svc.retrieve_context = AsyncMock(
        return_value=RetrievalResult(
            chunks=[],
            query="Q",
            total_found=0,
            formatted_context="",
            has_relevant_context=False,
        )
    )
    provider = PrimaryRAGProvider(
        retrieval_service=retrieval_svc,
        gemini_adapter=MagicMock(),
        sanitizer=PromptSanitizer(),
    )
    await provider.retrieve_for_query(
        user_id=uuid.uuid4(),
        course_id=uuid.uuid4(),
        query="Tư tưởng Hồ Chí Minh hình thành từ khi nào?",
    )
    retrieval_svc.retrieve_context.assert_awaited_once()
    kwargs = retrieval_svc.retrieve_context.await_args.kwargs
    assert kwargs["top_k"] == 5
    assert kwargs["min_similarity"] == pytest.approx(settings.rag_chat_abstain_threshold)


@pytest.mark.asyncio
async def test_chapter_scoped_chat_uses_sql_chapter_id_without_query_prefix(monkeypatch: pytest.MonkeyPatch) -> None:
    uid = uuid.uuid4()
    conv_id = uuid.uuid4()
    course_id = uuid.uuid4()
    chap_id = uuid.uuid4()
    doc_id = uuid.uuid4()

    conv = SimpleNamespace(
        id=conv_id,
        user_id=uid,
        title="Hỏi chương",
        course_id=course_id,
        conversation_type="rag",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    target_chapter = SimpleNamespace(
        id=chap_id,
        course_id=course_id,
        user_id=uid,
        chapter_index=2,
        title="Cơ sở hình thành",
        source_document_id=doc_id,
    )

    fake_chunk = RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=doc_id,
        document_title="POS361.docx",
        chunk_index=10,
        page_number=12,
        content="Cơ sở lý luận hình thành tư tưởng Hồ Chí Minh gồm chủ nghĩa Mác - Lênin.",
        similarity_score=0.72,
    )

    chat_repo = MagicMock()
    chat_repo.session = object()
    chat_repo.get_conversation = AsyncMock(return_value=conv)
    chat_repo.get_messages = AsyncMock(return_value=[])
    chat_repo.add_message = AsyncMock(
        side_effect=lambda **kw: SimpleNamespace(
            id=uuid.uuid4(),
            conversation_id=kw["conversation_id"],
            role=kw["role"],
            content=kw["content"],
            model_name=kw.get("model_name"),
            prompt_tokens=kw.get("prompt_tokens", 0),
            completion_tokens=kw.get("completion_tokens", 0),
            latency_ms=kw.get("latency_ms", 10),
            created_at=datetime.now(UTC),
            confidence_score=kw.get("confidence_score"),
            confidence_level=kw.get("confidence_level"),
            confidence_breakdown=kw.get("confidence_breakdown"),
            gate_decision=kw.get("gate_decision"),
        )
    )

    chap_repo_mock = MagicMock()
    chap_repo_mock.get_by_course_and_id = AsyncMock(return_value=target_chapter)
    monkeypatch.setattr("app.repositories.chapter_repo.ChapterRepository", lambda _sess: chap_repo_mock)

    chunk_repo = MagicMock()
    chunk_repo.search_similar_chunks = AsyncMock(return_value=[(SimpleNamespace(
        id=fake_chunk.chunk_id,
        document_id=doc_id,
        document=SimpleNamespace(title="POS361.docx"),
        chunk_index=10,
        page_number=12,
        content=fake_chunk.content,
    ), 0.72)])
    chunk_repo.search_lexical_chunks = AsyncMock(return_value=[])

    embed_adapter = MagicMock()
    embed_adapter.aembed_query = AsyncMock(return_value=[0.1] * 384)
    retrieval_svc = RetrievalService(chunk_repo=chunk_repo, embedding_adapter=embed_adapter)

    llm_adapter = MagicMock()
    llm_adapter.agenerate_text = AsyncMock(
        return_value=GeminiResponse(
            text="Cơ sở lý luận là chủ nghĩa Mác - Lênin [1].",
            model="deepseek-flash",
            prompt_tokens=300,
            completion_tokens=30,
            total_tokens=330,
            latency_ms=100,
        )
    )

    @asynccontextmanager
    async def _reserve(**_kw: object):
        yield

    quota_svc = MagicMock()
    quota_svc.reserve = _reserve
    usage_logger = MagicMock()
    usage_logger.log_ai_call = AsyncMock()

    svc = ChatService(
        chat_repo=chat_repo,
        gemini_adapter=llm_adapter,
        quota_service=quota_svc,
        usage_logger=usage_logger,
        retrieval_service=retrieval_svc,
        sanitizer=PromptSanitizer(),
    )

    await svc.send_message(
        user_id=uid,
        conversation_id=conv_id,
        content="Tiền đề lý luận quan trọng nhất là gì?",
        chapter_id=chap_id,
    )

    sim_kwargs = chunk_repo.search_similar_chunks.await_args.kwargs
    assert sim_kwargs["chapter_id"] == chap_id
    lex_kwargs = chunk_repo.search_lexical_chunks.await_args.kwargs
    assert lex_kwargs["chapter_id"] == chap_id
    # Query must NOT have "[Chương 2:" prepended
    embed_query_arg = embed_adapter.aembed_query.await_args.args[0]
    assert not embed_query_arg.startswith("[Chương ")
    assert lex_kwargs["query_text"] == "Tiền đề lý luận quan trọng nhất là gì?"

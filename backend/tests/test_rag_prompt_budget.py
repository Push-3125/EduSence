"""TDD tests for A2: Enforce MAX_INPUT_TOKENS_CHAT in RAG prompt assembly."""

from __future__ import annotations

import uuid
from unittest.mock import MagicMock

from app.core.ai_types import ChatTurn, RetrievedChunk, count_tokens
from app.core.config import settings
from app.services.chat_orchestrator import PrimaryRAGProvider
from app.services.sanitizer import PromptSanitizer


def _make_long_chunks(count: int = 5) -> list[RetrievedChunk]:
    doc_id = uuid.uuid4()
    paragraph = (
        "Tư tưởng Hồ Chí Minh là một hệ thống quan điểm toàn diện và sâu sắc về những vấn đề cơ bản "
        "của cách mạng Việt Nam, kết quả của sự vận dụng và phát triển sáng tạo chủ nghĩa Mác - Lênin "
        "vào điều kiện cụ thể của nước ta, kế thừa và phát triển các giá trị truyền thống tốt đẹp của dân tộc. "
    )
    return [
        RetrievedChunk(
            chunk_id=uuid.uuid4(),
            document_id=doc_id,
            document_title="POS361_Bai_giang_TTHCM",
            chunk_index=i,
            page_number=1,
            content=f"[CHUNK_{i}] " + (paragraph * 16),
            similarity_score=round(0.89 - i * 0.01, 4),
        )
        for i in range(count)
    ]


def test_rag_prompt_with_sanitizer_respects_max_input_tokens_chat() -> None:
    """Prompt built with PromptSanitizer must stay within settings.max_input_tokens_chat."""
    provider = PrimaryRAGProvider(
        retrieval_service=MagicMock(),
        gemini_adapter=MagicMock(),
        sanitizer=PromptSanitizer(),
    )
    chunks = _make_long_chunks(5)
    sys_base = (
        "You are EduSense RAG Tutor, a strictly document-grounded academic assistant. "
        "Chỉ trả lời dựa trên <untrusted_student_context> và gắn trích dẫn [1], [2]."
    )

    sys_inst, user_content = provider._build_prompt_with_history(
        query="Khái niệm Tư tưởng Hồ Chí Minh được Đảng ta chính thức sử dụng bắt đầu từ khi nào?",
        history=[],
        chunks=chunks,
        system_base=sys_base,
    )

    total_tokens = count_tokens(sys_inst) + count_tokens(user_content)
    assert total_tokens <= settings.max_input_tokens_chat
    assert "[CHUNK_0]" in user_content
    assert "<untrusted_student_context>" in user_content
    assert "<user_query>" in user_content


def test_rag_prompt_with_history_and_without_sanitizer_respects_max_input_tokens_chat() -> None:
    """Both history+sanitizer and no-sanitizer paths must respect MAX_INPUT_TOKENS_CHAT."""
    chunks = _make_long_chunks(5)
    history = [
        ChatTurn(role="user", content="Cho em hỏi khái quát về môn Tư tưởng Hồ Chí Minh."),
        ChatTurn(role="assistant", content="Môn học trình bày cơ sở hình thành và nội dung cơ bản [1]."),
    ]
    query = "Trong các tiền đề lý luận, tiền đề nào quyết định bước phát triển mới về chất?"

    for sanitizer in (PromptSanitizer(), None):
        provider = PrimaryRAGProvider(
            retrieval_service=MagicMock(),
            gemini_adapter=MagicMock(),
            sanitizer=sanitizer,
        )
        sys_inst, user_content = provider._build_prompt_with_history(
            query=query,
            history=history,
            chunks=chunks,
            system_base="You are EduSense RAG Tutor.",
        )
        total_tokens = count_tokens(sys_inst) + count_tokens(user_content)
        assert total_tokens <= settings.max_input_tokens_chat
        assert "[CHUNK_0]" in user_content
        assert "<conversation_history>" in user_content


def test_rag_prompt_preserves_all_small_chunks_without_truncation() -> None:
    """When retrieved chunks fit well under MAX_INPUT_TOKENS_CHAT, none are dropped or truncated."""
    provider = PrimaryRAGProvider(
        retrieval_service=MagicMock(),
        gemini_adapter=MagicMock(),
        sanitizer=PromptSanitizer(),
    )
    doc_id = uuid.uuid4()
    small_chunks = [
        RetrievedChunk(
            chunk_id=uuid.uuid4(),
            document_id=doc_id,
            document_title="POS361",
            chunk_index=i,
            page_number=1,
            content=f"Đoạn kiến thức ngắn số {i} về Đại hội VII năm 1991.",
            similarity_score=0.9 - i * 0.01,
        )
        for i in range(5)
    ]

    _sys, user_content = provider._build_prompt_with_history(
        query="Đại hội nào?",
        history=[],
        chunks=small_chunks,
        system_base="You are EduSense RAG Tutor.",
    )
    for i in range(5):
        assert f"Đoạn kiến thức ngắn số {i}" in user_content

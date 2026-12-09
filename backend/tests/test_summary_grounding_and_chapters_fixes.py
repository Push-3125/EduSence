"""Tests for course/chapter summary prompt grounding, chapter preservation, no chain-sync, and grounding gate."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.chapter_service import (
    ChapterService,
    ChapterServiceError,
    GeneratedChapterContent,
)
from app.services.course_summary_service import (
    ChapterItem,
    CourseSummaryError,
    CourseSummaryService,
    GeneratedCourseSummary,
)
from app.services.sanitizer import get_prompt_sanitizer


def _fake_quota() -> MagicMock:
    @asynccontextmanager
    async def _reserve(**_kwargs: object):
        yield SimpleNamespace(remaining=5)

    quota = MagicMock()
    quota.reserve = _reserve
    return quota


@pytest.mark.asyncio
async def test_course_summary_prompt_forbids_external_knowledge_and_preserves_real_chapters() -> None:
    course_id = uuid.uuid4()
    user_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    now = datetime.now(UTC)

    course = SimpleNamespace(id=course_id, user_id=user_id, name="Mạng máy tính", has_syllabus=False, syllabus_clos=None)
    doc = SimpleNamespace(id=doc_id, title="Slide1.pdf", original_file_name="slide1.pdf", created_at=now)
    chunks = [SimpleNamespace(id=uuid.uuid4(), content="Mô hình OSI gồm 7 tầng vật lý đến ứng dụng.")]

    course_repo = AsyncMock()
    course_repo.get_by_id.return_value = course
    doc_repo = AsyncMock()
    doc_repo.list_documents.return_value = ([doc], 1)
    chunk_repo = AsyncMock()
    chunk_repo.get_text_chunks_by_document.return_value = chunks

    summary_repo = AsyncMock()
    summary_repo.get_by_course_id.return_value = None
    summary_repo.upsert_summary.return_value = SimpleNamespace(
        id=uuid.uuid4(),
        course_id=course_id,
        user_id=user_id,
        overview="Mô hình OSI gồm 7 tầng.",
        chapters=[],
        key_concepts=[],
        source_document_ids=[doc_id],
        model_name="gemini-2.5-flash",
        status="completed",
        created_at=now,
        updated_at=now,
    )

    real_ch = SimpleNamespace(
        id=uuid.uuid4(),
        chapter_index=1,
        title="Slide 1: Mô hình OSI",
        short_description="",
        detailed_summary="",
        key_topics=[],
        status="pending",
        is_edited=False,
    )
    chapter_repo = AsyncMock()
    chapter_repo.list_by_course.return_value = [real_ch]

    gemini_adapter = MagicMock()
    gemini_adapter.model = "gemini-2.5-flash"
    gemini_adapter.agenerate_structured = AsyncMock(
        return_value=GeneratedCourseSummary(
            overview="Mô hình OSI gồm 7 tầng vật lý đến ứng dụng.",
            chapters=[
                ChapterItem(chapter_index=1, title="Tên AI tự đặt", description="D1", key_topics=[]),
                ChapterItem(chapter_index=2, title="Chương ảo", description="D2", key_topics=[]),
            ],
            key_concepts=[],
        )
    )

    service = CourseSummaryService(
        course_repo=course_repo,
        document_repo=doc_repo,
        chunk_repo=chunk_repo,
        summary_repo=summary_repo,
        gemini_adapter=gemini_adapter,
        usage_logger=AsyncMock(),
        quota_service=_fake_quota(),
        sanitizer=get_prompt_sanitizer(),
        chapter_repo=chapter_repo,
    )

    await service.generate_or_update_summary(user_id=user_id, course_id=course_id, force_refresh=True)

    sys_inst = gemini_adapter.agenerate_structured.await_args.kwargs["system_instruction"]
    assert "TUYỆT ĐỐI KHÔNG sử dụng kiến thức bên ngoài" in sys_inst
    chapter_repo.upsert_chapter.assert_not_awaited()


@pytest.mark.asyncio
async def test_course_summary_grounding_gate_blocks_ungrounded_output() -> None:
    course_id = uuid.uuid4()
    user_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    now = datetime.now(UTC)

    course = SimpleNamespace(id=course_id, user_id=user_id, name="Giải tích", has_syllabus=False, syllabus_clos=None)
    doc = SimpleNamespace(id=doc_id, title="Doc.pdf", original_file_name="doc.pdf", created_at=now)
    chunks = [SimpleNamespace(id=uuid.uuid4(), content="Giới hạn hàm số và đạo hàm.")]

    course_repo = AsyncMock()
    course_repo.get_by_id.return_value = course
    doc_repo = AsyncMock()
    doc_repo.list_documents.return_value = ([doc], 1)
    chunk_repo = AsyncMock()
    chunk_repo.get_text_chunks_by_document.return_value = chunks
    summary_repo = AsyncMock()
    summary_repo.get_by_course_id.return_value = None
    chapter_repo = AsyncMock()
    chapter_repo.list_by_course.return_value = []

    gemini_adapter = MagicMock()
    gemini_adapter.model = "gemini-2.5-flash"
    gemini_adapter.agenerate_structured = AsyncMock(
        return_value=GeneratedCourseSummary(
            overview="Hoàn toàn bịa đặt về nấu ăn và bóng đá.",
            chapters=[],
            key_concepts=[],
        )
    )

    # Orthogonal vectors -> cosine similarity = 0.0 < rag_chat_abstain_threshold
    embedding_adapter = MagicMock()

    async def _fake_embed(texts: list[str], input_type: str = "query") -> list[list[float]]:
        if input_type == "query":
            return [[1.0, 0.0] for _ in texts]
        return [[0.0, 1.0] for _ in texts]

    embedding_adapter.aembed_batch = AsyncMock(side_effect=_fake_embed)

    service = CourseSummaryService(
        course_repo=course_repo,
        document_repo=doc_repo,
        chunk_repo=chunk_repo,
        summary_repo=summary_repo,
        gemini_adapter=gemini_adapter,
        usage_logger=AsyncMock(),
        quota_service=_fake_quota(),
        sanitizer=get_prompt_sanitizer(),
        chapter_repo=chapter_repo,
        embedding_adapter=embedding_adapter,
    )

    with pytest.raises(CourseSummaryError, match="bám sát tài liệu"):
        await service.generate_or_update_summary(user_id=user_id, course_id=course_id, force_refresh=True)

    summary_repo.upsert_summary.assert_not_awaited()


@pytest.mark.asyncio
async def test_chapter_summarize_no_chain_sync_preserves_title_and_grounding_gate() -> None:
    course_id = uuid.uuid4()
    user_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    chapter_id = uuid.uuid4()
    now = datetime.now(UTC)

    course = SimpleNamespace(id=course_id, user_id=user_id, name="Hệ điều hành", syllabus_clos=[])
    chapter = SimpleNamespace(
        id=chapter_id,
        course_id=course_id,
        chapter_index=1,
        title="Chương 1: Tiến trình",
        short_description="",
        detailed_summary="",
        key_topics=[],
        key_concepts=[],
        source_document_id=doc_id,
        start_page=1,
        end_page=10,
        start_chunk_index=0,
        end_chunk_index=0,
        source_mode="textbook_toc",
        status="pending",
        created_at=now,
        updated_at=now,
        is_edited=False,
        clo_ids=[],
        summary_scope_mode="chapter_current",
    )

    course_repo = AsyncMock()
    course_repo.get_by_id_and_user.return_value = course
    chapter_repo = AsyncMock()
    chapter_repo.get_by_course_and_id.return_value = chapter

    async def _fake_update(ch: object, **kwargs: object) -> object:
        for k, v in kwargs.items():
            setattr(ch, k, v)
        return ch

    chapter_repo.update.side_effect = _fake_update
    chunk_repo = AsyncMock()
    chunk_repo.get_text_chunks_by_document.return_value = [
        SimpleNamespace(chunk_index=0, content="Tiến trình là một chương trình đang thực thi trong hệ điều hành.")
    ]
    summary_repo = AsyncMock()

    gemini_adapter = MagicMock()
    gemini_adapter.model = "gemini-2.5-flash"
    gemini_adapter.agenerate_structured = AsyncMock(
        return_value=GeneratedChapterContent(
            title="AI tự đổi tên chương",
            short_description="Giới thiệu tiến trình.",
            detailed_summary="Tiến trình là một chương trình đang thực thi trong hệ điều hành.",
            key_topics=["Tiến trình"],
            key_concepts=[],
        )
    )

    embedding_adapter = MagicMock()
    embedding_adapter.aembed_batch = AsyncMock(
        side_effect=lambda texts, input_type="query": [[1.0, 0.0] for _ in texts]
    )

    service = ChapterService(
        course_repo=course_repo,
        chapter_repo=chapter_repo,
        chunk_repo=chunk_repo,
        summary_repo=summary_repo,
        gemini_adapter=gemini_adapter,
        usage_logger=AsyncMock(),
        sanitizer=get_prompt_sanitizer(),
        embedding_adapter=embedding_adapter,
        quota_service=_fake_quota(),
    )

    dto = await service.summarize_chapter(user_id=user_id, course_id=course_id, chapter_id=chapter_id)
    assert dto.title == "Chương 1: Tiến trình"
    summary_repo.upsert_summary.assert_not_awaited()

    # Now verify grounding gate rejects ungrounded chapter summary & restores status
    embedding_adapter.aembed_batch = AsyncMock(
        side_effect=lambda texts, input_type="query": (
            [[1.0, 0.0] for _ in texts] if input_type == "query" else [[0.0, 1.0] for _ in texts]
        )
    )
    gemini_adapter.agenerate_structured = AsyncMock(
        return_value=GeneratedChapterContent(
            title="AI",
            short_description="Bịa đặt",
            detailed_summary="Công thức nấu phở bò Hà Nội.",
            key_topics=[],
            key_concepts=[],
        )
    )
    with pytest.raises(ChapterServiceError, match="bám sát tài liệu"):
        await service.summarize_chapter(user_id=user_id, course_id=course_id, chapter_id=chapter_id)
    assert chapter.status == "ready"

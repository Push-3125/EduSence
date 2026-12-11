"""TDD tests for A1: Vietnamese Hybrid BM25/Lexical + Vector Retrieval."""

from __future__ import annotations

import os
import socket
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy import delete
from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.repositories.chunk_repo import (
    DocumentChunk,
    DocumentChunkRepository,
    _extract_lexical_terms,
)
from app.repositories.document_repo import Document
from app.repositories.user_repo import User
from app.services.retrieval_service import RetrievalService


def test_extract_lexical_terms_strips_vietnamese_interrogatives() -> None:
    """Interrogatives and function words must be stripped so OR tsquery keeps topic terms."""
    q1 = "Khái niệm Tư tưởng Hồ Chí Minh được Đảng ta chính thức sử dụng bắt đầu từ khi nào?"
    terms = _extract_lexical_terms(q1)

    for expected in ("khái", "niệm", "tư", "tưởng", "hồ", "chí", "minh", "đảng", "đầu", "sử", "dụng"):
        assert expected in terms
    for stop in ("được", "ta", "từ", "khi", "nào"):
        assert stop not in terms
    assert len(terms) <= 16


def test_extract_lexical_terms_sanitizes_punctuation_and_operators() -> None:
    """Extracted terms never contain tsquery metacharacters (& | ! : * ( ) ')."""
    q = "What's (C++ & AI): siêu-tài liệu?! -- test"
    terms = _extract_lexical_terms(q)
    assert all(t.isalnum() for t in terms)


@pytest.mark.asyncio
async def test_search_lexical_chunks_uses_to_tsquery_and_filters_single_word_noise() -> None:
    """Lexical search must use OR to_tsquery, require embedded doc status, and guard against 1-word overlap."""
    user_id = uuid.uuid4()
    doc_id = uuid.uuid4()

    strong_chunk = SimpleNamespace(
        id=uuid.uuid4(),
        document_id=doc_id,
        chunk_index=3,
        page_number=1,
        content=(
            "Khái niệm Tư tưởng Hồ Chí Minh được Đảng Cộng sản Việt Nam "
            "chính thức sử dụng bắt đầu từ Đại hội VII năm 1991."
        ),
        document=SimpleNamespace(title="TTHCM"),
    )
    weak_noise_chunk = SimpleNamespace(
        id=uuid.uuid4(),
        document_id=doc_id,
        chunk_index=10,
        page_number=1,
        content="Nội dung giáo trình nói về tư duy biện chứng và phong cách đạo đức.",
        document=SimpleNamespace(title="TTHCM"),
    )

    captured_sql: list[str] = []
    mock_result = MagicMock()
    # Suppose Postgres returned both rows; overlap guard must keep only strong_chunk for Q1
    mock_result.all.return_value = [(weak_noise_chunk, 0.25), (strong_chunk, 0.20)]

    async def fake_execute(stmt: object, *args: object, **kwargs: object) -> MagicMock:
        compiled = stmt.compile(dialect=postgresql.dialect())  # type: ignore[attr-defined]
        captured_sql.append(str(compiled))
        return mock_result

    mock_session = AsyncMock()
    mock_session.execute.side_effect = fake_execute

    repo = DocumentChunkRepository(session=mock_session)
    hits = await repo.search_lexical_chunks(
        user_id=user_id,
        query_text="Khái niệm Tư tưởng Hồ Chí Minh được Đảng ta chính thức sử dụng từ khi nào?",
        limit=5,
    )

    assert len(captured_sql) == 1
    sql_lower = captured_sql[0].lower()
    assert "to_tsquery(" in sql_lower
    assert "plainto_tsquery(" not in sql_lower
    assert "documents.status" in sql_lower

    # weak_noise_chunk only matches "tư" -> rejected by multi-term overlap guard
    returned_ids = [c.id for c, _ in hits]
    assert strong_chunk.id in returned_ids
    assert weak_noise_chunk.id not in returned_ids


@pytest.mark.asyncio
async def test_retrieval_service_hybrid_widens_candidate_pool_to_rescue_rank21_chunk() -> None:
    """When hybrid BM25 is enabled, RetrievalService fetches >=30 vector and >=20 lexical candidates."""
    user_id = uuid.uuid4()
    doc_id = uuid.uuid4()

    noise_chunks = [
        (
            SimpleNamespace(
                id=uuid.uuid4(),
                document_id=doc_id,
                chunk_index=i,
                page_number=1,
                content=f"Đoạn văn tổng quát số {i} về lịch sử cách mạng Việt Nam.",
                document=SimpleNamespace(title="TTHCM"),
            ),
            round(0.89 - i * 0.001, 4),
        )
        for i in range(25)
    ]
    truth_chunk = SimpleNamespace(
        id=uuid.uuid4(),
        document_id=doc_id,
        chunk_index=16,
        page_number=1,
        content=(
            "Trong các tiền đề lý luận hình thành tư tưởng Hồ Chí Minh, "
            "chủ nghĩa Mác - Lênin giữ vai trò quyết định bước phát triển mới về chất."
        ),
        document=SimpleNamespace(title="TTHCM"),
    )
    all_vector = noise_chunks[:20] + [(truth_chunk, 0.8645)] + noise_chunks[20:]

    recorded_limits: dict[str, int] = {}

    async def mock_vector(*, limit: int, **kwargs: object) -> list[tuple[object, float]]:
        recorded_limits["vector"] = limit
        return all_vector[:limit]

    async def mock_lexical(*, limit: int, **kwargs: object) -> list[tuple[object, float]]:
        recorded_limits["lexical"] = limit
        return [(truth_chunk, 0.85)]

    chunk_repo = MagicMock()
    chunk_repo.search_similar_chunks = AsyncMock(side_effect=mock_vector)
    chunk_repo.search_lexical_chunks = AsyncMock(side_effect=mock_lexical)

    embed_adapter = MagicMock()
    embed_adapter.aembed_query = AsyncMock(return_value=[0.1] * 384)

    svc = RetrievalService(chunk_repo=chunk_repo, embedding_adapter=embed_adapter)
    result = await svc.retrieve_context(
        user_id=user_id,
        query=(
            "Trong các tiền đề lý luận hình thành tư tưởng Hồ Chí Minh, "
            "tiền đề nào giữ vai trò quyết định bước phát triển mới về chất?"
        ),
        top_k=5,
        min_similarity=0.5,
    )

    assert recorded_limits["vector"] >= 30
    assert recorded_limits["lexical"] >= 20
    assert result.chunks[0].chunk_id == truth_chunk.id


@pytest.mark.asyncio
async def test_search_lexical_chunks_filters_single_word_false_positive_for_out_of_scope() -> None:
    """Out-of-scope query sharing only 1 word with a chunk must yield 0 lexical hits."""
    doc_id = uuid.uuid4()
    ethics_chunk = SimpleNamespace(
        id=uuid.uuid4(),
        document_id=doc_id,
        chunk_index=5,
        page_number=1,
        content="Hồ Chí Minh bàn về đạo đức cách mạng: cần, kiệm, liêm, chính.",
        document=SimpleNamespace(title="TTHCM"),
    )
    mock_result = MagicMock()
    mock_result.all.return_value = [(ethics_chunk, 0.1)]
    mock_session = AsyncMock()
    mock_session.execute.return_value = mock_result

    repo = DocumentChunkRepository(session=mock_session)
    hits = await repo.search_lexical_chunks(
        user_id=uuid.uuid4(),
        query_text="Công thức tính đạo hàm của sin(x) là gì?",
        limit=5,
    )
    assert hits == []


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_postgres_lexical_search_matches_vietnamese_question_and_rejects_out_of_scope() -> None:
    """Live PostgreSQL test: OR to_tsquery + overlap guard retrieves Vietnamese Q1 & skips failed docs."""
    test_db_url = os.environ.get("TEST_DATABASE_URL")
    if not test_db_url:
        try:
            socket.gethostbyname("postgres")
            test_db_url = (
                "postgresql+asyncpg://edusense:edusense_dev_password@postgres:5432/edusense_test"
            )
        except socket.gaierror:
            pytest.skip("TEST_DATABASE_URL not set and postgres host unreachable")

    engine = create_async_engine(test_db_url, echo=False)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    user_id = uuid.uuid4()
    embedded_doc_id = uuid.uuid4()
    failed_doc_id = uuid.uuid4()
    chunk_q1_id = uuid.uuid4()
    chunk_other_id = uuid.uuid4()
    chunk_failed_id = uuid.uuid4()
    dummy_vec = [0.0] * 384
    dummy_vec[0] = 1.0

    try:
        async with factory() as session:
            session.add(
                User(
                    id=user_id,
                    email=f"rag_lex_{uuid.uuid4().hex[:8]}@edusense.local",
                    password_hash="not-used",
                    is_active=True,
                    is_email_verified=True,
                    current_plan_code="free",
                )
            )
            await session.flush()
            session.add_all(
                [
                    Document(
                        id=embedded_doc_id,
                        user_id=user_id,
                        title="POS361 Bài giảng",
                        original_file_name="tthcm.docx",
                        storage_object_key=f"test/{embedded_doc_id}.docx",
                        file_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        file_size_bytes=1024,
                        status="embedded",
                        total_chunks=2,
                        chunks_processed=2,
                    ),
                    Document(
                        id=failed_doc_id,
                        user_id=user_id,
                        title="Scan PDF Lỗi",
                        original_file_name="scan.pdf",
                        storage_object_key=f"test/{failed_doc_id}.pdf",
                        file_type="application/pdf",
                        file_size_bytes=512,
                        status="failed",
                        total_chunks=0,
                        chunks_processed=0,
                    ),
                ]
            )
            await session.flush()
            session.add_all(
                [
                    DocumentChunk(
                        id=chunk_q1_id,
                        document_id=embedded_doc_id,
                        chunk_index=0,
                        page_number=1,
                        content=(
                            "Khái niệm Tư tưởng Hồ Chí Minh được Đảng ta chính thức sử dụng "
                            "bắt đầu từ Đại hội đại biểu toàn quốc lần thứ VII năm 1991."
                        ),
                        token_count=30,
                        embedding=dummy_vec,
                    ),
                    DocumentChunk(
                        id=chunk_other_id,
                        document_id=embedded_doc_id,
                        chunk_index=1,
                        page_number=1,
                        content="Chuẩn mực đạo đức cách mạng gồm cần, kiệm, liêm, chính.",
                        token_count=15,
                        embedding=dummy_vec,
                    ),
                    DocumentChunk(
                        id=chunk_failed_id,
                        document_id=failed_doc_id,
                        chunk_index=0,
                        page_number=1,
                        content="Khái niệm Tư tưởng Hồ Chí Minh năm 1991 trong bản lỗi.",
                        token_count=15,
                        embedding=dummy_vec,
                    ),
                ]
            )
            await session.commit()

        async with factory() as query_session:
            repo = DocumentChunkRepository(query_session)
            hits = await repo.search_lexical_chunks(
                user_id=user_id,
                query_text="Khái niệm Tư tưởng Hồ Chí Minh được Đảng ta chính thức sử dụng bắt đầu từ khi nào?",
                limit=5,
            )
            assert [c.id for c, _ in hits] == [chunk_q1_id]

            # Out-of-scope sharing at most 1 random word ("đạo") must return empty
            oos_hits = await repo.search_lexical_chunks(
                user_id=user_id,
                query_text="Công thức tính đạo hàm của sin(x) là gì?",
                limit=5,
            )
            assert oos_hits == []
    finally:
        async with factory() as cleanup_session:
            await cleanup_session.execute(
                delete(Document).where(Document.id.in_([embedded_doc_id, failed_doc_id]))
            )
            await cleanup_session.execute(delete(User).where(User.id == user_id))
            await cleanup_session.commit()
        await engine.dispose()


@pytest.mark.asyncio
async def test_retrieval_service_deduplicates_normalized_content_before_top_k_hybrid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Identical normalized chunks (NFC/NFD, whitespace, case) must collapse before slicing top-K."""
    from app.core.config import settings

    monkeypatch.setattr(settings, "hybrid_bm25_enabled", True)
    user_id = uuid.uuid4()
    doc1 = uuid.uuid4()
    doc2 = uuid.uuid4()

    text_nfc = "Tư tưởng Hồ Chí Minh lấy chủ nghĩa Mác - Lênin làm nền tảng lý luận."
    text_nfd_ws = "tư   tưởng HỒ CHÍ\nMINH lấy chủ nghĩa mác - lênin làm nền tảng lý luận."

    dup_a = SimpleNamespace(
        id=uuid.uuid4(),
        document_id=doc1,
        chunk_index=1,
        page_number=1,
        content=text_nfc,
        document=SimpleNamespace(title="Doc A"),
    )
    dup_b = SimpleNamespace(
        id=uuid.uuid4(),
        document_id=doc2,
        chunk_index=1,
        page_number=1,
        content=text_nfd_ws,
        document=SimpleNamespace(title="Doc B"),
    )
    unique_chunks = [
        SimpleNamespace(
            id=uuid.uuid4(),
            document_id=doc1,
            chunk_index=10 + i,
            page_number=2 + i,
            content=f"Nội dung độc nhất số {i} về phương pháp cách mạng Việt Nam.",
            document=SimpleNamespace(title="Doc A"),
        )
        for i in range(4)
    ]

    chunk_repo = MagicMock()
    chunk_repo.search_similar_chunks = AsyncMock(
        return_value=[
            (dup_a, 0.90),
            (dup_b, 0.89),
            (unique_chunks[0], 0.86),
            (unique_chunks[1], 0.84),
            (unique_chunks[2], 0.82),
            (unique_chunks[3], 0.80),
        ]
    )
    chunk_repo.search_lexical_chunks = AsyncMock(
        return_value=[
            (dup_a, 0.88),
            (dup_b, 0.87),
            (unique_chunks[0], 0.70),
            (unique_chunks[1], 0.65),
            (unique_chunks[2], 0.60),
            (unique_chunks[3], 0.55),
        ]
    )

    embed_adapter = MagicMock()
    embed_adapter.aembed_query = AsyncMock(return_value=[0.1] * 384)

    svc = RetrievalService(chunk_repo=chunk_repo, embedding_adapter=embed_adapter)
    result = await svc.retrieve_context(
        user_id=user_id,
        query="nền tảng lý luận",
        top_k=5,
        min_similarity=0.5,
    )

    returned_ids = [c.chunk_id for c in result.chunks]
    assert len(returned_ids) == 5
    # Only highest-scoring copy (dup_a) kept; dup_b collapsed so unique_chunks[3] enters top-5
    assert dup_a.id in returned_ids
    assert dup_b.id not in returned_ids
    assert unique_chunks[3].id in returned_ids


@pytest.mark.asyncio
async def test_retrieval_service_dedup_keeps_highest_score_copy_vector_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When identical content appears twice with different scores in vector-only mode, keep highest score."""
    from app.core.config import settings

    monkeypatch.setattr(settings, "hybrid_bm25_enabled", False)
    user_id = uuid.uuid4()
    doc1 = uuid.uuid4()
    doc2 = uuid.uuid4()

    low_copy = SimpleNamespace(
        id=uuid.uuid4(),
        document_id=doc1,
        chunk_index=0,
        page_number=1,
        content="Độc lập dân tộc gắn liền với chủ nghĩa xã hội.",
        document=SimpleNamespace(title="Doc 1"),
    )
    high_copy = SimpleNamespace(
        id=uuid.uuid4(),
        document_id=doc2,
        chunk_index=0,
        page_number=1,
        content="  độc lập dân tộc   gắn liền với chủ nghĩa xã hội. ",
        document=SimpleNamespace(title="Doc 2"),
    )
    other = SimpleNamespace(
        id=uuid.uuid4(),
        document_id=doc1,
        chunk_index=2,
        page_number=3,
        content="Đại đoàn kết toàn dân tộc là chiến lược lâu dài.",
        document=SimpleNamespace(title="Doc 1"),
    )

    chunk_repo = MagicMock()
    chunk_repo.search_similar_chunks = AsyncMock(
        return_value=[(low_copy, 0.78), (other, 0.85), (high_copy, 0.92)]
    )
    embed_adapter = MagicMock()
    embed_adapter.aembed_query = AsyncMock(return_value=[0.1] * 384)

    svc = RetrievalService(chunk_repo=chunk_repo, embedding_adapter=embed_adapter)
    result = await svc.retrieve_context(
        user_id=user_id,
        query="độc lập dân tộc",
        top_k=2,
        min_similarity=0.5,
    )

    assert [c.chunk_id for c in result.chunks] == [high_copy.id, other.id]
    assert result.chunks[0].similarity_score == pytest.approx(0.92)


@pytest.mark.asyncio
async def test_retrieval_service_dedup_fuses_cross_copy_vector_and_lexical_hits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Identical content in vector (copy A) and lexical (copy B) merges into 1 RRF entry."""
    from app.core.config import settings

    monkeypatch.setattr(settings, "hybrid_bm25_enabled", True)
    user_id = uuid.uuid4()
    text = "Chủ nghĩa Mác - Lênin là thế giới quan và phương pháp luận khoa học."

    copy_vec = SimpleNamespace(
        id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        chunk_index=4,
        page_number=5,
        content=text,
        document=SimpleNamespace(title="Doc Vec"),
    )
    copy_lex = SimpleNamespace(
        id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        chunk_index=4,
        page_number=5,
        content=f"  {text}  ",
        document=SimpleNamespace(title="Doc Lex"),
    )
    distractor_a = SimpleNamespace(
        id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        chunk_index=1,
        page_number=1,
        content="Nội dung nhiễu A.",
        document=SimpleNamespace(title="Doc Vec"),
    )
    distractor_b = SimpleNamespace(
        id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        chunk_index=2,
        page_number=2,
        content="Nội dung nhiễu B.",
        document=SimpleNamespace(title="Doc Vec"),
    )

    chunk_repo = MagicMock()
    chunk_repo.search_similar_chunks = AsyncMock(
        return_value=[(distractor_a, 0.88), (copy_vec, 0.84), (distractor_b, 0.80)]
    )
    chunk_repo.search_lexical_chunks = AsyncMock(
        return_value=[(copy_lex, 0.91), (distractor_a, 0.60)]
    )
    embed_adapter = MagicMock()
    embed_adapter.aembed_query = AsyncMock(return_value=[0.1] * 384)

    svc = RetrievalService(chunk_repo=chunk_repo, embedding_adapter=embed_adapter)
    result = await svc.retrieve_context(
        user_id=user_id,
        query="chủ nghĩa Mác - Lênin",
        top_k=3,
        min_similarity=0.5,
    )

    returned_ids = [c.chunk_id for c in result.chunks]
    assert len(returned_ids) == 3
    assert copy_vec.id in returned_ids
    assert copy_lex.id not in returned_ids


def test_rag_candidate_limits_defaults_meet_wave1_thresholds() -> None:
    """Configured vector and lexical candidate pools must default to >=60 and >=150."""
    from app.core.config import settings

    assert settings.rag_vector_candidate_limit >= 60
    assert settings.rag_lexical_candidate_limit >= 150


@pytest.mark.asyncio
async def test_retrieval_service_uses_configured_vector_limit_to_rescue_rank48_chunk(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Widened vector_limit (>=60) rescues a rank-48 vector + rank-2 lexical chunk (Q3 scenario)."""
    from app.core.config import settings

    monkeypatch.setattr(settings, "hybrid_bm25_enabled", True)
    user_id = uuid.uuid4()
    doc_id = uuid.uuid4()

    noise_chunks = [
        (
            SimpleNamespace(
                id=uuid.uuid4(),
                document_id=doc_id,
                chunk_index=i,
                page_number=1,
                content=f"Đoạn văn tổng quát thứ {i} về đạo đức cách mạng.",
                document=SimpleNamespace(title="TTHCM"),
            ),
            round(0.869 - i * 0.0003, 4),
        )
        for i in range(55)
    ]
    q3_chunk = SimpleNamespace(
        id=uuid.uuid4(),
        document_id=doc_id,
        chunk_index=167,
        page_number=1,
        content=(
            "Sự ham muốn tột bậc của Người là làm sao cho nước ta được hoàn toàn độc lập, "
            "dân ta được hoàn toàn tự do, đồng bào ai cũng có cơm ăn áo mặc, ai cũng được học hành."
        ),
        document=SimpleNamespace(title="TTHCM"),
    )
    all_vector = noise_chunks[:47] + [(q3_chunk, 0.8514)] + noise_chunks[47:]
    recorded_limits: list[int] = []

    async def mock_vector(*, limit: int, **kwargs: object) -> list[tuple[object, float]]:
        recorded_limits.append(limit)
        return all_vector[:limit]

    async def mock_lexical(*, limit: int, **kwargs: object) -> list[tuple[object, float]]:
        # Lexical hits rank q3_chunk #2 alongside one other chunk so q3 enters top-5 via dual RRF
        return [(noise_chunks[8][0], 0.70), (q3_chunk, 0.69)]

    chunk_repo = MagicMock()
    chunk_repo.search_similar_chunks = AsyncMock(side_effect=mock_vector)
    chunk_repo.search_lexical_chunks = AsyncMock(side_effect=mock_lexical)
    embed_adapter = MagicMock()
    embed_adapter.aembed_query = AsyncMock(return_value=[0.1] * 384)

    svc = RetrievalService(chunk_repo=chunk_repo, embedding_adapter=embed_adapter)
    result = await svc.retrieve_context(
        user_id=user_id,
        query='Nội dung "ham muốn tột bậc" của Chủ tịch Hồ Chí Minh nói về điều gì?',
        top_k=5,
        min_similarity=0.5,
    )

    assert recorded_limits[-1] >= 60
    assert q3_chunk.id in [c.chunk_id for c in result.chunks]

    # Verify runtime config override propagates
    monkeypatch.setattr(settings, "rag_vector_candidate_limit", 90)
    await svc.retrieve_context(user_id=user_id, query="ham muốn tột bậc", top_k=5, min_similarity=0.5)
    assert recorded_limits[-1] == 90


@pytest.mark.asyncio
async def test_search_lexical_chunks_uses_configured_candidate_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SQL candidate_limit in search_lexical_chunks must honor >=150 config and runtime overrides."""
    from app.core.config import settings

    captured_params: list[dict[str, object]] = []
    mock_result = MagicMock()
    mock_result.all.return_value = []

    async def fake_execute(stmt: object, *args: object, **kwargs: object) -> MagicMock:
        compiled = stmt.compile(dialect=postgresql.dialect())  # type: ignore[attr-defined]
        captured_params.append(dict(compiled.params))
        return mock_result

    mock_session = AsyncMock()
    mock_session.execute.side_effect = fake_execute
    repo = DocumentChunkRepository(session=mock_session)

    await repo.search_lexical_chunks(user_id=uuid.uuid4(), query_text="ham muốn tột bậc", limit=20)
    assert any(isinstance(v, int) and v >= 150 for v in captured_params[-1].values())

    monkeypatch.setattr(settings, "rag_lexical_candidate_limit", 210)
    await repo.search_lexical_chunks(user_id=uuid.uuid4(), query_text="ham muốn tột bậc", limit=20)
    assert 210 in captured_params[-1].values()



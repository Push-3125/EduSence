"""Unit tests for AI question normalization and deduplication."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.question_generation_service import QuestionGenerationService


def _build_service(
    *,
    existing_db_contents: list[tuple[str, str]] | None = None,
    embedding_adapter: object | None = None,
    random_db_rows: list[object] | None = None,
) -> QuestionGenerationService:
    question_repo = MagicMock()
    question_repo.session = None
    question_repo.find_similar_question = AsyncMock(return_value=None)
    question_repo.list_existing_question_contents = AsyncMock(
        return_value=existing_db_contents or []
    )
    question_repo.get_random_questions_for_course = AsyncMock(
        return_value=random_db_rows or []
    )

    return QuestionGenerationService(
        question_repo=question_repo,
        document_repo=MagicMock(),
        chunk_repo=MagicMock(),
        gemini_adapter=MagicMock(),
        usage_logger=MagicMock(),
        quota_service=MagicMock(),
        sanitizer=MagicMock(),
        course_repo=MagicMock(),
        embedding_adapter=embedding_adapter,  # type: ignore[arg-type]
        chapter_repo=MagicMock(),
    )


def test_normalize_question_text_strips_prefixes_markdown_and_punctuation() -> None:
    norm = QuestionGenerationService._normalize_question_text
    assert norm("Câu 1: **CMMI** là gì?") == norm("cmmi là gì")
    assert norm("Question 2. `Scrum` hoạt động như thế nào?!") == norm(
        "Scrum hoạt động như thế nào"
    )
    assert norm("1)   Độ phức tạp   của QuickSort là bao nhiêu? ") == norm(
        "độ phức tạp của quicksort là bao nhiêu"
    )


def test_normalize_question_text_preserves_digits_and_math_operators() -> None:
    norm = QuestionGenerationService._normalize_question_text
    q_add = norm("Tính giá trị biểu thức 2 + 3 * 4 = ?")
    q_sub = norm("Tính giá trị biểu thức 2 - 3 * 4 = ?")
    q_num = norm("Tính giá trị biểu thức 2 + 3 * 5 = ?")

    assert q_add != q_sub
    assert q_add != q_num
    assert "+" in q_add and "*" in q_add and "=" in q_add


def test_lexical_near_duplicate_guards_short_and_numeric_questions() -> None:
    norm = QuestionGenerationService._normalize_question_text
    near = QuestionGenerationService._is_lexical_near_duplicate

    # Short distinct CS terms must NOT be merged
    assert near(norm("Tìm kiếm nhị phân"), norm("Tìm kiếm tuyến tính")) is False
    assert (
        near(
            norm("So sánh tìm kiếm nhị phân"),
            norm("So sánh tìm kiếm tuyến tính"),
        )
        is False
    )

    # Long math/CS problems differing in numeric parameters must NOT be merged
    math_a = norm(
        "Cho mảng đã sắp xếp gồm 10 phần tử nguyên dương, hãy tính số phép so sánh tối đa của tìm kiếm nhị phân."
    )
    math_b = norm(
        "Cho mảng đã sắp xếp gồm 20 phần tử nguyên dương, hãy tính số phép so sánh tối đa của tìm kiếm nhị phân."
    )
    assert near(math_a, math_b) is False

    # Long near-duplicate Vietnamese questions differing only trivially MUST be caught
    dup_a = norm(
        "Trong mô hình trưởng thành năng lực CMMI, mức độ nào tập trung vào việc chuẩn hóa quy trình tổ chức trên"
        " toàn hệ thống?"
    )
    dup_b = norm(
        "Trong mô hình trưởng thành năng lực CMMI, mức độ nào tập trung vào việc chuẩn hóa quy trình tổ chức toàn"
        " hệ thống?"
    )
    assert near(dup_a, dup_b) is True


@pytest.mark.asyncio
async def test_deduplicate_removes_normalized_and_near_duplicates_when_embedding_fails() -> None:
    failing_embedder = MagicMock()
    failing_embedder.aembed_batch = AsyncMock(side_effect=RuntimeError("Embedding API 429"))

    service = _build_service(embedding_adapter=failing_embedder)
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()

    batch = [
        {
            "question_type": "multiple_choice",
            "content": "Câu 1: Trong mô hình CMMI, mức độ nào tập trung chuẩn hóa quy trình trên toàn bộ tổ chức hiện nay?",  # noqa: E501
            "options": ["Mức 1", "Mức 2", "Mức 3", "Mức 4"],
        },
        {
            # Exact duplicate after normalization (prefix, markdown, punctuation)
            "question_type": "multiple_choice",
            "content": "Câu 2. Trong mô hình **CMMI**, mức độ nào tập trung chuẩn hóa quy trình trên toàn bộ tổ chức hiện nay!",  # noqa: E501
            "options": ["Mức 1", "Mức 2", "Mức 3", "Mức 4"],
        },
        {
            # Lexical near-duplicate when embedding fails
            "question_type": "multiple_choice",
            "content": "Trong mô hình CMMI, mức độ nào tập trung chuẩn hóa quy trình trên toàn tổ chức hiện nay?",
            "options": ["Mức 1", "Mức 2", "Mức 3", "Mức 4"],
        },
        {
            # Distinct question with different math numbers must be kept
            "question_type": "multiple_choice",
            "content": "Tính độ phức tạp thời gian cho cây tìm kiếm nhị phân cân bằng có 16 nút và chiều cao h = 4.",
            "options": ["O(1)", "O(log n)", "O(n)", "O(n^2)"],
        },
        {
            "question_type": "multiple_choice",
            "content": "Tính độ phức tạp thời gian cho cây tìm kiếm nhị phân cân bằng có 32 nút và chiều cao h = 5.",
            "options": ["O(1)", "O(log n)", "O(n)", "O(n^2)"],
        },
    ]

    result = await service._prepare_embeddings_and_deduplicate(
        user_id=user_id,
        course_id=course_id,
        questions_data=batch,
    )

    assert len(result) == 3
    assert result[0]["content"].startswith("Câu 1:")
    assert "16 nút" in result[1]["content"]
    assert "32 nút" in result[2]["content"]


@pytest.mark.asyncio
async def test_deduplicate_blocks_existing_course_db_and_reused_questions() -> None:
    service = _build_service(
        existing_db_contents=[
            ("multiple_choice", "Câu 5: Khái niệm **kiểm thử hồi quy** trong đảm bảo chất lượng phần mềm là gì?"),
        ],
        embedding_adapter=None,
    )
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()

    reused_questions = [
        (
            "multiple_choice",
            "Trong quy trình quản lý chất lượng phần mềm, mục tiêu chính của hoạt động rà soát mã nguồn định kỳ là gì?",
        )
    ]

    batch = [
        {
            # Matches existing DB question after normalization
            "question_type": "multiple_choice",
            "content": "Khái niệm kiểm thử hồi quy trong đảm bảo chất lượng phần mềm là gì?",
        },
        {
            # Matches reused question (near-duplicate)
            "question_type": "multiple_choice",
            "content": "Trong quy trình quản lý chất lượng phần mềm, mục tiêu chính của hoạt động rà soát mã nguồn là gì?",  # noqa: E501
        },
        {
            # Brand new distinct question
            "question_type": "multiple_choice",
            "content": "Phân biệt giữa xác minh (Verification) và thẩm định (Validation) trong vòng đời phát triển phần mềm.",  # noqa: E501
        },
    ]

    result = await service._prepare_embeddings_and_deduplicate(
        user_id=user_id,
        course_id=course_id,
        questions_data=batch,
        exclude_questions=reused_questions,
    )

    assert len(result) == 1
    assert "Verification" in result[0]["content"]


@pytest.mark.asyncio
async def test_sample_db_questions_respects_normalized_exclusions_and_exhausted_pool() -> None:
    db_rows = [
        SimpleNamespace(
            course_id=uuid.uuid4(),
            chapter_id=None,
            question_type="multiple_choice",
            content="Câu 1: **Kiểm thử đơn vị** là gì?",
            options=["A", "B", "C", "D"],
            correct_answer="A",
            explanation="Giải thích",
            difficulty="medium",
            taxonomy_level="comprehension",
            chapter_index=1,
            chapter_name="Chương 1",
            question_embedding=None,
        ),
        SimpleNamespace(
            course_id=uuid.uuid4(),
            chapter_id=None,
            question_type="multiple_choice",
            content="Kiểm thử tích hợp kiểm tra điều gì?",
            options=["A", "B", "C", "D"],
            correct_answer="B",
            explanation="Giải thích",
            difficulty="medium",
            taxonomy_level="comprehension",
            chapter_index=1,
            chapter_name="Chương 1",
            question_embedding=None,
        ),
    ]

    service = _build_service(random_db_rows=db_rows)
    sampled = await service._sample_db_questions(
        user_id=uuid.uuid4(),
        course_id=uuid.uuid4(),
        type_counts={"multiple_choice": 5},  # request more than available pool
        exclude_contents={"kiểm thử đơn vị là gì"},
    )

    # First row excluded via normalized text; pool exhaustion handled safely returning 1 item
    assert len(sampled) == 1
    assert "Kiểm thử tích hợp" in sampled[0]["content"]

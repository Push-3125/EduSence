"""Unit tests for ExportService (PDF & DOCX, YC 10, Audit #10, #27, #42, #48)."""

from __future__ import annotations

import io
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest
from docx import Document as DocxDocument
from pypdf import PdfReader

from app.services.export_service import (
    MEDIA_TYPE_DOCX,
    MEDIA_TYPE_PDF,
    ExportForbiddenError,
    ExportNotFoundError,
    ExportService,
    ExportValidationError,
    build_content_disposition,
    convert_latex_to_readable,
    sanitize_filename_ascii,
    sanitize_storage_filename,
    strip_xml_control_chars,
)


class _FakeQuestionRepo:
    def __init__(self, banks: dict[tuple[uuid.UUID, uuid.UUID], Any]) -> None:
        self._banks = banks

    async def get_bank(self, user_id: uuid.UUID, bank_id: uuid.UUID) -> Any | None:
        return self._banks.get((user_id, bank_id))


class _FakePracticeRepo:
    def __init__(
        self,
        stats: dict[tuple[uuid.UUID, uuid.UUID], dict[str, Any]],
        attempts: dict[tuple[uuid.UUID, uuid.UUID], Any],
    ) -> None:
        self._stats = stats
        self._attempts = attempts

    async def get_bank_attempt_stats(
        self, user_id: uuid.UUID, bank_id: uuid.UUID
    ) -> dict[str, Any]:
        return self._stats.get(
            (user_id, bank_id),
            {"total_attempts": 0, "completed_attempts": 0},
        )

    async def get_attempt(self, user_id: uuid.UUID, attempt_id: uuid.UUID) -> Any | None:
        return self._attempts.get((user_id, attempt_id))


class _FakeCLORepo:
    def __init__(self, clos: dict[uuid.UUID, Any]) -> None:
        self._clos = clos

    async def list_by_ids(
        self,
        clo_ids: list[uuid.UUID],
        course_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> list[Any]:
        return [
            c
            for cid in clo_ids
            if (c := self._clos.get(cid)) is not None
            and c.course_id == course_id
            and c.user_id == user_id
        ]


def _make_sample_fixture() -> tuple[
    uuid.UUID,
    uuid.UUID,
    uuid.UUID,
    uuid.UUID,
    ExportService,
]:
    owner_id = uuid.uuid4()
    other_user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    bank_id = uuid.uuid4()
    clo1_id = uuid.uuid4()
    q1_id = uuid.uuid4()
    q2_id = uuid.uuid4()
    graded_attempt_id = uuid.uuid4()
    in_progress_attempt_id = uuid.uuid4()

    # Contains Vietnamese diacritics, bold markdown, LaTeX, currency, ragged Markdown table, and \x0c control char
    q1 = SimpleNamespace(
        id=q1_id,
        question_type="multiple_choice",
        difficulty="medium",
        content=(
            "Cho **thuật toán tìm kiếm nhị phân**\x0c với độ phức tạp $O(\\log_2 n)$ và giá $5 and $10.\n"
            "Xét bảng so sánh (thiếu cột ở hàng 2):\n\n"
            "| Thuật toán | Tốt nhất | Trung bình |\n"
            "|---|---|---|\n"
            "| Binary Search | $O(1)$ | $O(\\log_2 n)$ |\n"
            "| Linear Search | $O(1)$ |"
        ),
        options=[
            "Độ phức tạp là $O(\\log_2 n)$ khi mảng đã sắp xếp",
            "Độ phức tạp là $O(n^2)$ với mọi đầu vào",
        ],
        correct_answer="A. Độ phức tạp là $O(\\log_2 n)$",
        explanation=(
            "Mỗi bước chia đôi khoảng tìm kiếm nên sau $k$ bước còn $\\frac{n}{2^k} \\le 1$.\n\n"
            "| Bước | Kích thước |\n"
            "|---|---|\n"
            "| 1 | $n/2$ |\n"
            "| 2 | $n/4$"
        ),
        clo_ids=[str(clo1_id)],
        chapter_name="Chương 1: Độ phức tạp thuật toán",
    )
    q2 = SimpleNamespace(
        id=q2_id,
        question_type="short_answer",
        difficulty="hard",
        content="Tính đạo hàm của $\\sin x + \\sqrt{x^2 + 1}$ khi $x \\ge 0$.",
        options=None,
        correct_answer="$\\cos x + \\frac{x}{\\sqrt{x^2 + 1}}$",
        explanation="Áp dụng quy tắc đạo hàm hàm hợp.",
        clo_ids=[str(clo1_id)],
        chapter_name="Chương 1: Độ phức tạp thuật toán",
    )

    course = SimpleNamespace(id=course_id, name="Cấu trúc dữ liệu & Giải thuật")
    bank = SimpleNamespace(
        id=bank_id,
        user_id=owner_id,
        course_id=course_id,
        course=course,
        name="Đề ôn tập Chương 1: Độ phức tạp",
        chapter_name="Chương 1: Độ phức tạp thuật toán",
        questions=[q1, q2],
        effective_questions=[q1, q2],
    )

    res1 = SimpleNamespace(
        question_id=q1_id,
        question=q1,
        answer_text="A",
        score=5.0,
        max_score=5.0,
        reference_answer=q1.correct_answer,
        feedback="Chính xác hoàn toàn\x0c!\n\n| Tiêu chí | Điểm |\n|---|---|\n| Hiểu bản chất | 5/5 |",
        rationale="Khớp đáp án A.",
    )
    res2 = SimpleNamespace(
        question_id=q2_id,
        question=q2,
        answer_text="cos x",
        score=2.5,
        max_score=5.0,
        reference_answer=q2.correct_answer,
        feedback="Đúng phần $\\cos x$, thiếu phần căn thức.",
        rationale="Thiếu thành phần thứ hai.",
    )

    graded_attempt = SimpleNamespace(
        id=graded_attempt_id,
        user_id=owner_id,
        question_bank_id=bank_id,
        status="graded",
        total_score=7.5,
        max_score=10.0,
        graded_at=datetime(2026, 5, 1, 10, 30, tzinfo=UTC),
        bank=bank,
        results=[res1, res2],
    )
    in_progress_attempt = SimpleNamespace(
        id=in_progress_attempt_id,
        user_id=owner_id,
        question_bank_id=bank_id,
        status="in_progress",
        total_score=None,
        max_score=10.0,
        graded_at=None,
        bank=bank,
        results=[],
    )

    clo1 = SimpleNamespace(
        id=clo1_id,
        course_id=course_id,
        user_id=owner_id,
        code="CLO1",
    )

    service = ExportService(
        question_repo=_FakeQuestionRepo({(owner_id, bank_id): bank}),
        practice_repo=_FakePracticeRepo(
            stats={(owner_id, bank_id): {"total_attempts": 1, "completed_attempts": 1}},
            attempts={
                (owner_id, graded_attempt_id): graded_attempt,
                (owner_id, in_progress_attempt_id): in_progress_attempt,
            },
        ),
        clo_repo=_FakeCLORepo({clo1_id: clo1}),
    )
    return owner_id, other_user_id, bank_id, graded_attempt_id, service


def test_latex_conversion_preserves_currency_and_converts_math() -> None:
    out = convert_latex_to_readable(
        "Giá vé từ $5 and $10 nhưng độ phức tạp là $O(\\log_2 n)$ và $\\frac{1}{2} \\le \\sin x + \\sqrt{x^2}$."
    )
    assert "$5 and $10" in out
    assert "log₂ n" in out or "log2 n" in out
    assert "(1)/(2)" in out
    assert "≤" in out
    assert "sin x" in out
    assert "√(x²)" in out


def test_xml_control_chars_and_header_sanitization() -> None:
    assert strip_xml_control_chars("Xin chào\x0c\x00\x0b\nThế giới") == "Xin chào\nThế giới"
    assert sanitize_filename_ascii("Đề ôn tập Chương 1: Độ phức tạp") == "De_on_tap_Chuong_1_Do_phuc_tap"

    header = build_content_disposition("evil\r\nX-Injected: 1; Đề kiểm tra.pdf")
    assert "\r" not in header and "\n" not in header
    assert 'filename="' in header
    assert "filename*=UTF-8''" in header

    storage_name = sanitize_storage_filename("../../bài nộp\r\n1.pdf")
    assert ".." not in storage_name and "/" not in storage_name and "\n" not in storage_name
    assert storage_name.endswith(".pdf")


@pytest.mark.asyncio
async def test_export_question_bank_pdf_and_docx_both_modes() -> None:
    owner_id, other_user_id, bank_id, _, service = _make_sample_fixture()

    # questions_only: PDF & DOCX succeed and do NOT include answers/explanations
    pdf_q = await service.export_question_bank(owner_id, bank_id, fmt="pdf", mode="questions_only")
    assert pdf_q.media_type == MEDIA_TYPE_PDF
    assert pdf_q.content.startswith(b"%PDF")
    reader_q = PdfReader(io.BytesIO(pdf_q.content))
    pdf_q_text = "\n".join(page.extract_text() or "" for page in reader_q.pages)
    assert "[CLO1]" in pdf_q_text
    assert "$5 and $10" in pdf_q_text
    assert "Áp dụng quy tắc đạo hàm" not in pdf_q_text

    docx_q = await service.export_question_bank(owner_id, bank_id, fmt="docx", mode="questions_only")
    assert docx_q.media_type == MEDIA_TYPE_DOCX
    doc_q = DocxDocument(io.BytesIO(docx_q.content))
    docx_q_text = "\n".join(p.text for p in doc_q.paragraphs)
    assert "[CLO1]" in docx_q_text
    assert len(doc_q.tables) >= 1
    assert "Áp dụng quy tắc đạo hàm" not in docx_q_text

    # with_answers: PDF & DOCX include answers, explanations, and Markdown tables inside explanations
    pdf_a = await service.export_question_bank(owner_id, bank_id, fmt="pdf", mode="with_answers")
    assert pdf_a.content.startswith(b"%PDF")
    pdf_a_text = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(pdf_a.content)).pages)
    assert "Áp dụng quy tắc đạo hàm" in pdf_a_text

    docx_a = await service.export_question_bank(owner_id, bank_id, fmt="docx", mode="with_answers")
    doc_a = DocxDocument(io.BytesIO(docx_a.content))
    # Table in q1 stem + table in q1 explanation => at least 2 Word tables
    assert len(doc_a.tables) >= 2

    # IDOR check: another user gets ExportNotFoundError (404)
    with pytest.raises(ExportNotFoundError):
        await service.export_question_bank(other_user_id, bank_id, fmt="pdf", mode="questions_only")

    # Invalid format rejected
    with pytest.raises(ExportValidationError):
        await service.export_question_bank(owner_id, bank_id, fmt="txt", mode="questions_only")


@pytest.mark.asyncio
async def test_export_with_answers_locked_until_graded() -> None:
    owner_id, _, bank_id, _, service = _make_sample_fixture()
    service.practice_repo._stats[(owner_id, bank_id)] = {
        "total_attempts": 1,
        "completed_attempts": 0,
    }
    with pytest.raises(ExportForbiddenError):
        await service.export_question_bank(owner_id, bank_id, fmt="pdf", mode="with_answers")


@pytest.mark.asyncio
async def test_export_practice_attempt_pdf_docx_and_guards() -> None:
    owner_id, other_user_id, _, graded_attempt_id, service = _make_sample_fixture()

    pdf_payload = await service.export_practice_attempt(owner_id, graded_attempt_id, fmt="pdf")
    assert pdf_payload.content.startswith(b"%PDF")
    pdf_text = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(pdf_payload.content)).pages)
    assert "7.50 / 10.00" in pdf_text
    assert "[CLO1]" in pdf_text
    assert "Chính xác hoàn toàn" in pdf_text

    docx_payload = await service.export_practice_attempt(owner_id, graded_attempt_id, fmt="docx")
    doc = DocxDocument(io.BytesIO(docx_payload.content))
    all_para_text = "\n".join(p.text for p in doc.paragraphs)
    assert "7.50 / 10.00" in all_para_text
    assert "Chính xác hoàn toàn" in all_para_text
    # Table in stem + explanation + feedback => at least 3 tables
    assert len(doc.tables) >= 3

    # IDOR check -> 404
    with pytest.raises(ExportNotFoundError):
        await service.export_practice_attempt(other_user_id, graded_attempt_id, fmt="docx")

    # In-progress attempt -> 403
    in_progress_id = next(
        aid
        for (uid, aid), att in service.practice_repo._attempts.items()
        if uid == owner_id and att.status == "in_progress"
    )
    with pytest.raises(ExportForbiddenError):
        await service.export_practice_attempt(owner_id, in_progress_id, fmt="pdf")


def test_render_pdf_concurrent_vietnamese_thread_safe() -> None:
    """Concurrent ReportLab PDF builds sharing Unicode TTF fonts must not race in makeSubset()."""
    from concurrent.futures import ThreadPoolExecutor

    from app.services.export_service import (
        _ExportDocumentSnapshot,
        _ExportQuestionItem,
        _render_pdf,
    )

    snapshot = _ExportDocumentSnapshot(
        title="Bộ đề Kiểm tra Tư tưởng Hồ Chí Minh — Chương 1–6",
        subtitle="EduSense — Đề bài kèm đáp án & giải thích",
        course_name="Tư tưởng Hồ Chí Minh (POS 361)",
        mode="with_answers",
        exported_at="11/12/2026 21:00",
        metadata_lines=[
            "Môn học: Tư tưởng Hồ Chí Minh",
            "Số câu hỏi: 12 | Chế độ: Đề bài kèm đáp án & giải thích",
        ],
        questions=[
            _ExportQuestionItem(
                index=idx,
                question_type="multiple_choice" if idx % 2 else "essay",
                difficulty="medium",
                content=(
                    f"Câu {idx}: Phân tích quan điểm về độc lập dân tộc gắn liền với chủ nghĩa xã hội "
                    "và các ký tự tổ hợp tiếng Việt: ă, â, đ, ê, ô, ơ, ư, ệ, ộ, ự, ữ, ẳ, ặ, ẩ, ậ, ể, ễ, ổ, ỗ, ở, ỡ."
                ),
                options=[
                    "A. Độc lập tự do là quyền thiêng liêng bất khả xâm phạm",
                    "B. Phát triển kinh tế tri thức hiện đại hóa",
                    "C. Xây dựng khối đại đoàn kết toàn dân tộc",
                    "D. Kết hợp sức mạnh dân tộc với sức mạnh thời đại",
                ],
                correct_answer="A. Độc lập tự do là quyền thiêng liêng bất khả xâm phạm",
                explanation="Giải thích chi tiết có dấu tiếng Việt đầy đủ: ệ, ộ, ự, ữ, ẳ, ặ, ẩ, ậ.",
                clo_codes=["CLO1", "CLO2"],
            )
            for idx in range(1, 13)
        ],
    )

    workers = 8
    rounds = 4
    for _ in range(rounds):
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = [executor.submit(_render_pdf, snapshot) for _ in range(workers)]
            results = [fut.result() for fut in futures]

        assert len(results) == workers
        for pdf_bytes in results:
            assert pdf_bytes.startswith(b"%PDF")
            assert len(pdf_bytes) > 1000


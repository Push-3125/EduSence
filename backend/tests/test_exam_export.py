"""Comprehensive unit, integration, and authorization tests for Exam & Attempt Export (PDF & DOCX).

Validates:
- Scope: Export-only (PDF & DOCX) with embedded Unicode fonts (Vietnamese diacritics), LaTeX math, and tables.
- Modes: `questions_only` (hides answers/explanations/CLOs) vs `with_answers` (includes answers, explanations, citations, [CLOx]).
- Targets:
  1. Chapter review question bank (`preset_type='chapter_review'`)
  2. Personalized weak-chapter question bank (`bank_type='weak_chapter'`)
  3. Midterm / Final mock exam (`preset_type='midterm' | 'final'`), including 403 ExamLockedError when prerequisites unmet
  4. Graded practice attempt review (`GET /api/v1/practice/attempts/{attempt_id}/export`) with student answers, attached files, per-question scores, AI feedback, and essay rubric breakdown table
- Security & Boundary Cases:
  * 401 Unauthorized without token
  * 404 Not Found when Student B tries to export Student A's bank or attempt (strict tenant isolation)
  * 400 Bad Request when question bank has 0 questions
  * 409 Conflict when practice attempt is still `in_progress` or `grading`
  * 422 Unprocessable Entity on invalid `format` or `mode`
"""

from __future__ import annotations

import io
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import docx
import pypdf
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.core.security import create_access_token
from app.main import app
from app.repositories.course_repo import Course, CourseRepository, get_course_repo
from app.repositories.practice_repo import (
    AttemptFile,
    PracticeAnswerResult,
    PracticeAttempt,
    PracticeRepository,
    get_practice_repo,
)
from app.repositories.question_repo import (
    Question,
    QuestionBank,
    QuestionRepository,
    get_question_repo,
)
from app.repositories.user_repo import Role, User, UserProfile, UserRepository, get_user_repo
from app.services.exporters.clo_resolver import normalize_clo_code, resolve_question_clos
from app.services.exporters.content_parser import (
    MathDisplayBlock,
    ParagraphBlock,
    TableBlock,
    parse_markdown_blocks,
)
from app.services.exporters.math_renderer import latex_to_omml_xml, render_latex_to_png


# ---------------------------------------------------------------------------
# In-Memory Fakes for API & Service Integration
# ---------------------------------------------------------------------------


class FakeExportUserRepo(UserRepository):
    def __init__(self) -> None:
        self.users: dict[uuid.UUID, User] = {}
        self.student_role = Role(
            id=uuid.uuid4(),
            name="student",
            description="Student role",
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return self.users.get(user_id)

    def seed_student(self, full_name: str, email: str) -> User:
        uid = uuid.uuid4()
        now = datetime.now(UTC)
        user = User(
            id=uid,
            email=email,
            password_hash="hashed",
            is_active=True,
            is_email_verified=True,
            current_plan_code="pro",
            created_at=now,
            updated_at=now,
        )
        user.roles = [self.student_role]
        user.profile = UserProfile(
            user_id=uid,
            full_name=full_name,
            created_at=now,
            updated_at=now,
        )
        self.users[uid] = user
        return user


class FakeExportCourseRepo(CourseRepository):
    def __init__(self) -> None:
        self.courses: dict[uuid.UUID, Course] = {}

    async def get_by_id_and_user(
        self, course_id: uuid.UUID, user_id: uuid.UUID
    ) -> Course | None:
        c = self.courses.get(course_id)
        if c and c.user_id == user_id:
            return c
        return None


class FakeExportQuestionRepo(QuestionRepository):
    def __init__(self) -> None:
        self.banks: dict[uuid.UUID, QuestionBank] = {}

    async def get_bank(
        self, user_id: uuid.UUID, bank_id: uuid.UUID
    ) -> QuestionBank | None:
        b = self.banks.get(bank_id)
        if b and b.user_id == user_id:
            return b
        return None

    async def list_banks(
        self,
        user_id: uuid.UUID,
        skip: int = 0,
        limit: int = 50,
        course_id: uuid.UUID | None = None,
        include_invalid: bool = False,
    ) -> tuple[list[QuestionBank], int]:
        items = [
            b
            for b in self.banks.values()
            if b.user_id == user_id and (course_id is None or b.course_id == course_id)
        ]
        return items[skip : skip + limit], len(items)


class FakeExportPracticeRepo(PracticeRepository):
    def __init__(self) -> None:
        self.attempts: dict[uuid.UUID, PracticeAttempt] = {}

    async def get_attempt(
        self, user_id: uuid.UUID, attempt_id: uuid.UUID
    ) -> PracticeAttempt | None:
        a = self.attempts.get(attempt_id)
        if a and a.user_id == user_id:
            return a
        return None

    async def list_attempts(
        self,
        user_id: uuid.UUID,
        bank_id: uuid.UUID | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[list[PracticeAttempt], int]:
        items = [
            a
            for a in self.attempts.values()
            if a.user_id == user_id
            and (bank_id is None or a.question_bank_id == bank_id)
        ]
        return items[skip : skip + limit], len(items)


# ---------------------------------------------------------------------------
# Unit Tests: Content Parser, Math Renderer & CLO Resolver
# ---------------------------------------------------------------------------


def test_parse_markdown_blocks_handles_vietnamese_math_currency_and_gfm_table() -> None:
    sample = (
        "Chi phí gói dịch vụ là $100 nhưng độ phức tạp thuật toán là $T(n) = 2T(n/2) + \\Theta(n)$.\n\n"
        "| Thuật toán | Xấu nhất |\n"
        "| --- | --- |\n"
        "| Quick Sort | $O(n^2)$ |\n"
        "| Heap Sort | $O(n \\log n)$ |\n\n"
        "$$\n\\sum_{i=1}^{n} i = \\frac{n(n+1)}{2}\n$$"
    )
    blocks = parse_markdown_blocks(sample)
    assert len(blocks) == 3
    assert isinstance(blocks[0], ParagraphBlock)
    # Currency $100 stays plain text while $T(n)...$ is parsed as math
    math_spans = [sp for sp in blocks[0].spans if sp.kind == "math"]
    assert len(math_spans) == 1
    assert "2T(n/2)" in math_spans[0].text
    assert any("$100" in sp.text for sp in blocks[0].spans if sp.kind == "text")

    assert isinstance(blocks[1], TableBlock)
    assert blocks[1].headers == ["Thuật toán", "Xấu nhất"]
    assert len(blocks[1].rows) == 2

    assert isinstance(blocks[2], MathDisplayBlock)
    assert "\\frac{n(n+1)}{2}" in blocks[2].latex


def test_math_renderer_produces_valid_word_omml_and_300dpi_png() -> None:
    omml_bytes = latex_to_omml_xml(r"\sum_{i=1}^{n} i = \frac{n(n+1)}{2}", display=True)
    assert omml_bytes is not None
    assert b"oMathPara" in omml_bytes
    assert b"<m:f>" in omml_bytes

    png_res = render_latex_to_png(r"\frac{n(n+1)}{2}", dpi=300)
    assert png_res is not None
    png_bytes, w_mm, h_mm = png_res
    assert png_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    assert w_mm > 0 and h_mm > 0


def test_clo_resolver_three_tier_logic() -> None:
    assert normalize_clo_code("clo-02") == "CLO2"

    course_with_clos = Course(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        name="Cấu trúc Dữ liệu & Giải thuật",
        has_syllabus=True,
        syllabus_clos=[
            {"code": "CLO1", "description": "Phân tích độ phức tạp tiệm cận", "topics": ["Master Theorem", "Đệ quy"]},
            {"code": "CLO2", "description": "Vận dụng thuật toán sắp xếp và cây nhị phân", "topics": ["Heap Sort", "Quick Sort"]},
        ],
    )

    # 1. Explicit metadata wins
    q_explicit = Question(
        id=uuid.uuid4(),
        question_bank_id=uuid.uuid4(),
        question_type="multiple_choice",
        content="Câu hỏi kiểm tra",
        citation_metadata={"clo_codes": ["clo 3"]},
    )
    assert resolve_question_clos(q_explicit, course=course_with_clos) == ["CLO3"]

    # 2. Keyword overlap on course.syllabus_clos
    q_legacy = Question(
        id=uuid.uuid4(),
        question_bank_id=uuid.uuid4(),
        question_type="short_answer",
        content="Giải thích vì sao Heap Sort có bộ nhớ phụ O(1) so với Quick Sort?",
        chapter_name="Sắp xếp",
    )
    assert resolve_question_clos(q_legacy, course=course_with_clos) == ["CLO2"]

    # 3. Course without syllabus never invents fake CLOs
    course_no_clos = Course(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        name="Nhập môn Lập trình",
        has_syllabus=False,
        syllabus_clos=[],
    )
    assert resolve_question_clos(q_legacy, course=course_no_clos) == []


# ---------------------------------------------------------------------------
# API Integration & Authorization Fixture
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def export_test_env():
    user_repo = FakeExportUserRepo()
    course_repo = FakeExportCourseRepo()
    question_repo = FakeExportQuestionRepo()
    practice_repo = FakeExportPracticeRepo()

    student_a = user_repo.seed_student("Mai Thị Lành", "lanh.student@dtu.edu.vn")
    student_b = user_repo.seed_student("Trần Văn Bình", "binh.student@dtu.edu.vn")

    course = Course(
        id=uuid.uuid4(),
        user_id=student_a.id,
        course_code="CS201",
        name="Cấu trúc Dữ liệu & Giải thuật",
        has_syllabus=True,
        syllabus_clos=[
            {"code": "CLO1", "description": "Phân tích độ phức tạp Master Theorem", "topics": ["Master Theorem"]},
            {"code": "CLO2", "description": "Thuật toán sắp xếp nâng cao", "topics": ["Heap Sort", "Quick Sort"]},
        ],
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    course_repo.courses[course.id] = course

    def make_sample_questions(bank_id: uuid.UUID) -> list[Question]:
        now = datetime.now(UTC)
        q1 = Question(
            id=uuid.uuid4(),
            question_bank_id=bank_id,
            course_id=course.id,
            question_type="multiple_choice",
            content="Cho hệ thức truy hồi $T(n) = 2T(n/2) + \\Theta(n)$. Độ phức tạp theo Master Theorem là:",
            options=["Θ(n)", "Θ(n log n)", "Θ(n²)", "Θ(log n)"],
            correct_answer="Θ(n log n)",
            explanation="Theo Trường hợp 2 của Định lý Thợ, $T(n) = \\Theta(n \\log n)$.",
            difficulty="medium",
            taxonomy_level="comprehension",
            chapter_index=3,
            chapter_name="Phân tích thuật toán",
            citation_metadata={
                "clo_codes": ["CLO1"],
                "document_name": "Giao_trinh_CTDL.pdf",
                "page_number": 42,
            },
            created_at=now,
            updated_at=now,
        )
        q2 = Question(
            id=uuid.uuid4(),
            question_bank_id=bank_id,
            course_id=course.id,
            question_type="essay",
            content=(
                "Dựa trên bảng đặc trưng dưới đây, phân tích suy biến Quick Sort qua tổng "
                "$$\\sum_{i=1}^{n-1} i = \\frac{n(n-1)}{2}$$\n\n"
                "| Thuật toán | Tốt nhất | Xấu nhất |\n"
                "| --- | --- | --- |\n"
                "| Quick Sort | O(n log n) | O(n²) |\n"
                "| Heap Sort | O(n log n) | O(n log n) |"
            ),
            options=None,
            correct_answer="Chọn chốt ngẫu nhiên (Randomized Pivot) hoặc trung vị 3 phần tử (Median-of-Three).",
            explanation="Tránh phân hoạch lệch (n-1, 0) trên mảng đã có thứ tự.",
            difficulty="hard",
            taxonomy_level="advanced_application",
            chapter_index=3,
            chapter_name="Sắp xếp",
            citation_metadata={"clo_codes": ["CLO2"]},
            created_at=now,
            updated_at=now,
        )
        return [q1, q2]

    # 1. Chapter review bank (Ch. 1) + Ch. 2 bank (uncompleted initially)
    now = datetime.now(UTC)
    ch1_id = uuid.uuid4()
    ch1_bank = QuestionBank(
        id=ch1_id,
        user_id=student_a.id,
        course_id=course.id,
        name="Ôn tập Chương 3: Phân tích Thuật toán & Sắp xếp",
        description="Bộ câu hỏi ôn tập chương có tiếng Việt, toán học và bảng biểu",
        bank_type="chapter",
        preset_type="chapter_review",
        chapter_index=3,
        chapter_name="Phân tích Thuật toán & Sắp xếp",
        status="ACTIVE",
        question_count=2,
        created_at=now,
        updated_at=now,
    )
    ch1_bank.questions = make_sample_questions(ch1_id)
    ch1_bank.bank_items = []
    ch1_bank.course = course
    question_repo.banks[ch1_bank.id] = ch1_bank

    ch2_id = uuid.uuid4()
    ch2_bank = QuestionBank(
        id=ch2_id,
        user_id=student_a.id,
        course_id=course.id,
        name="Ôn tập Chương 4: Cây Nhị Phân",
        bank_type="chapter",
        preset_type="chapter_review",
        chapter_index=4,
        status="ACTIVE",
        question_count=2,
        created_at=now,
        updated_at=now,
    )
    ch2_bank.questions = make_sample_questions(ch2_id)
    ch2_bank.bank_items = []
    ch2_bank.course = course
    question_repo.banks[ch2_bank.id] = ch2_bank

    # 2. Personalized weak-chapter bank
    weak_id = uuid.uuid4()
    weak_bank = QuestionBank(
        id=weak_id,
        user_id=student_a.id,
        course_id=course.id,
        name="Bộ đề cá nhân hóa chương yếu: Quy hoạch động & Sắp xếp",
        bank_type="weak_chapter",
        preset_type=None,
        status="ACTIVE",
        question_count=2,
        created_at=now,
        updated_at=now,
    )
    weak_bank.questions = make_sample_questions(weak_id)
    weak_bank.bank_items = []
    weak_bank.course = course
    question_repo.banks[weak_bank.id] = weak_bank

    # 3. Final exam bank (locked until BOTH ch1_bank and ch2_bank are completed!)
    final_id = uuid.uuid4()
    final_bank = QuestionBank(
        id=final_id,
        user_id=student_a.id,
        course_id=course.id,
        name="Đề thi thử Cuối kỳ CS201",
        bank_type="course_preset",
        preset_type="final",
        status="ACTIVE",
        question_count=2,
        created_at=now,
        updated_at=now,
    )
    final_bank.questions = make_sample_questions(final_id)
    final_bank.bank_items = []
    final_bank.course = course
    question_repo.banks[final_bank.id] = final_bank

    # 4. Empty bank (0 questions)
    empty_bank = QuestionBank(
        id=uuid.uuid4(),
        user_id=student_a.id,
        course_id=course.id,
        name="Bộ đề rỗng",
        bank_type="custom",
        status="ACTIVE",
        question_count=0,
        created_at=now,
        updated_at=now,
    )
    empty_bank.questions = []
    empty_bank.bank_items = []
    question_repo.banks[empty_bank.id] = empty_bank

    # 5. Graded attempt on ch1_bank (completes 1 of 2 chapters -> unlocks Midterm if any, Final still locked!)
    graded_attempt = PracticeAttempt(
        id=uuid.uuid4(),
        user_id=student_a.id,
        question_bank_id=ch1_bank.id,
        status="graded",
        total_score=8.5,
        max_score=10.0,
        started_at=now,
        submitted_at=now,
        graded_at=now,
        created_at=now,
        updated_at=now,
    )
    graded_attempt.bank = ch1_bank
    q_mc, q_essay = ch1_bank.questions[0], ch1_bank.questions[1]
    graded_attempt.results = [
        PracticeAnswerResult(
            id=uuid.uuid4(),
            attempt_id=graded_attempt.id,
            question_id=q_mc.id,
            answer_text="Θ(n log n)",
            score=4.0,
            max_score=4.0,
            feedback="Chính xác! Áp dụng đúng Trường hợp 2 Master Theorem.",
            rationale="Đối chiếu trực tiếp Giáo trình trang 42.",
            reference_answer="Θ(n log n)",
            graded_at=now,
            created_at=now,
            updated_at=now,
        ),
        PracticeAnswerResult(
            id=uuid.uuid4(),
            attempt_id=graded_attempt.id,
            question_id=q_essay.id,
            answer_text="Mảng tăng dần chọn chốt đầu gây độ phức tạp O(n²). Khắc phục bằng chọn chốt ngẫu nhiên.",
            score=4.5,
            max_score=6.0,
            feedback="Giải thích đúng phân hoạch lệch nhưng thiếu chiến lược Median-of-Three.",
            rationale="Cần nêu đủ 2 chiến lược chọn pivot.",
            reference_answer="Randomized Pivot và Median-of-Three.",
            rubric_breakdown=[
                {
                    "criterion_name": "Phân tích suy biến O(n²)",
                    "awarded_points": 3.0,
                    "max_points": 3.0,
                    "comment": "Giải thích rõ ràng.",
                },
                {
                    "criterion_name": "Đề xuất 2 kỹ thuật chọn chốt",
                    "awarded_points": 1.5,
                    "max_points": 3.0,
                    "comment": "Mới nêu 1/2 kỹ thuật.",
                },
            ],
            graded_at=now,
            created_at=now,
            updated_at=now,
        ),
    ]
    graded_attempt.files = [
        AttemptFile(
            id=uuid.uuid4(),
            attempt_id=graded_attempt.id,
            question_id=q_essay.id,
            user_id=student_a.id,
            minio_key="attempts/bai_lam_tu_luan.pdf",
            file_name="bai_lam_tu_luan.pdf",
            file_type="application/pdf",
            file_size_bytes=12400,
            created_at=now,
        )
    ]
    practice_repo.attempts[graded_attempt.id] = graded_attempt

    # 6. In-progress (ungraded) attempt
    in_progress_attempt = PracticeAttempt(
        id=uuid.uuid4(),
        user_id=student_a.id,
        question_bank_id=ch1_bank.id,
        status="in_progress",
        total_score=None,
        max_score=10.0,
        started_at=now,
        created_at=now,
        updated_at=now,
    )
    in_progress_attempt.bank = ch1_bank
    in_progress_attempt.results = []
    in_progress_attempt.files = []
    practice_repo.attempts[in_progress_attempt.id] = in_progress_attempt

    app.dependency_overrides[get_user_repo] = lambda: user_repo
    app.dependency_overrides[get_course_repo] = lambda: course_repo
    app.dependency_overrides[get_question_repo] = lambda: question_repo
    app.dependency_overrides[get_practice_repo] = lambda: practice_repo

    token_a = create_access_token(subject=str(student_a.id))
    token_b = create_access_token(subject=str(student_b.id))

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield {
            "client": client,
            "token_a": token_a,
            "token_b": token_b,
            "student_a": student_a,
            "ch1_bank": ch1_bank,
            "ch2_bank": ch2_bank,
            "weak_bank": weak_bank,
            "final_bank": final_bank,
            "empty_bank": empty_bank,
            "graded_attempt": graded_attempt,
            "in_progress_attempt": in_progress_attempt,
            "practice_repo": practice_repo,
        }

    app.dependency_overrides.clear()


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _extract_docx_all_text(docx_bytes: bytes) -> tuple[str, docx.Document]:
    doc = docx.Document(io.BytesIO(docx_bytes))
    parts = [p.text for p in doc.paragraphs]
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                parts.append(cell.text)
    return "\n".join(parts), doc


@pytest.mark.asyncio
async def test_export_question_bank_pdf_modes_questions_only_vs_with_answers(
    export_test_env: dict[str, Any],
) -> None:
    client: AsyncClient = export_test_env["client"]
    headers = {"Authorization": f"Bearer {export_test_env['token_a']}"}
    bank = export_test_env["ch1_bank"]

    # 1. Mode: questions_only
    res_q = await client.get(
        f"/api/v1/question-banks/{bank.id}/export?format=pdf&mode=questions_only",
        headers=headers,
    )
    assert res_q.status_code == 200
    assert res_q.headers["content-type"] == "application/pdf"
    assert "De-bai.pdf" in res_q.headers["content-disposition"]
    assert res_q.content.startswith(b"%PDF-")

    text_q = _extract_pdf_text(res_q.content)
    assert "Ôn tập Chương 3: Phân tích Thuật toán & Sắp xếp" in text_q
    assert "Họ và tên SV" in text_q
    # Must NOT leak answer explanation or [CLO1] in questions_only mode
    assert "Định lý Thợ" not in text_q
    assert "[CLO1]" not in text_q

    # 2. Mode: with_answers
    res_a = await client.get(
        f"/api/v1/question-banks/{bank.id}/export?format=pdf&mode=with_answers",
        headers=headers,
    )
    assert res_a.status_code == 200
    assert res_a.content.startswith(b"%PDF-")
    assert "Kem-dap-an.pdf" in res_a.headers["content-disposition"]

    text_a = _extract_pdf_text(res_a.content)
    assert "[CLO1]" in text_a
    assert "[CLO2]" in text_a
    assert "Định lý Thợ" in text_a
    assert "Giao_trinh_CTDL.pdf" in text_a


@pytest.mark.asyncio
async def test_export_weak_chapter_bank_docx_contains_vietnamese_omml_and_tables(
    export_test_env: dict[str, Any],
) -> None:
    client: AsyncClient = export_test_env["client"]
    headers = {"Authorization": f"Bearer {export_test_env['token_a']}"}
    weak_bank = export_test_env["weak_bank"]

    res = await client.get(
        f"/api/v1/question-banks/{weak_bank.id}/export?format=docx&mode=with_answers",
        headers=headers,
    )
    assert res.status_code == 200
    assert (
        res.headers["content-type"]
        == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    assert res.content.startswith(b"PK\x03\x04")

    full_text, doc = _extract_docx_all_text(res.content)
    assert "BỘ ĐỀ CÁ NHÂN HÓA CHƯƠNG YẾU" in full_text
    assert "Quy hoạch động & Sắp xếp" in full_text
    assert "[CLO1]" in full_text
    assert "Median-of-Three" in full_text
    # Verify GFM comparison table + answer boxes were rendered as real Word tables
    assert len(doc.tables) >= 2
    # Verify native Word OMML equation element (<m:oMath>) exists in document XML
    xml_bytes = doc.element.xml.encode("utf-8")
    assert b"oMath" in xml_bytes


@pytest.mark.asyncio
async def test_export_final_exam_enforces_lock_then_succeeds_when_unlocked(
    export_test_env: dict[str, Any],
) -> None:
    client: AsyncClient = export_test_env["client"]
    headers = {"Authorization": f"Bearer {export_test_env['token_a']}"}
    final_bank = export_test_env["final_bank"]
    ch2_bank = export_test_env["ch2_bank"]
    practice_repo: FakeExportPracticeRepo = export_test_env["practice_repo"]
    student_a = export_test_env["student_a"]

    # Locked initially (only 1/2 chapter banks completed)
    locked_res = await client.get(
        f"/api/v1/question-banks/{final_bank.id}/export?format=pdf&mode=questions_only",
        headers=headers,
    )
    assert locked_res.status_code == 403

    # Complete ch2_bank -> unlocks Final exam
    now = datetime.now(UTC)
    ch2_attempt = PracticeAttempt(
        id=uuid.uuid4(),
        user_id=student_a.id,
        question_bank_id=ch2_bank.id,
        status="graded",
        total_score=9.0,
        max_score=10.0,
        started_at=now,
        submitted_at=now,
        graded_at=now,
        created_at=now,
        updated_at=now,
    )
    practice_repo.attempts[ch2_attempt.id] = ch2_attempt

    unlocked_res = await client.get(
        f"/api/v1/question-banks/{final_bank.id}/export?format=pdf&mode=with_answers",
        headers=headers,
    )
    assert unlocked_res.status_code == 200
    assert unlocked_res.content.startswith(b"%PDF-")
    assert "BÀI THI THỬ CUỐI KỲ" in _extract_pdf_text(unlocked_res.content)


@pytest.mark.asyncio
async def test_export_graded_attempt_review_pdf_and_docx_includes_answers_scores_and_rubric(
    export_test_env: dict[str, Any],
) -> None:
    client: AsyncClient = export_test_env["client"]
    headers = {"Authorization": f"Bearer {export_test_env['token_a']}"}
    attempt = export_test_env["graded_attempt"]

    # PDF export
    res_pdf = await client.get(
        f"/api/v1/practice/attempts/{attempt.id}/export?format=pdf",
        headers=headers,
    )
    assert res_pdf.status_code == 200
    assert res_pdf.content.startswith(b"%PDF-")
    pdf_txt = _extract_pdf_text(res_pdf.content)
    assert "Mai Thị Lành" in pdf_txt
    assert "8.5 / 10.0" in pdf_txt
    assert "bai_lam_tu_luan.pdf" in pdf_txt
    assert "Phân tích suy biến O(n²)" in pdf_txt
    assert "Mới nêu 1/2 kỹ thuật" in pdf_txt

    # DOCX export
    res_docx = await client.get(
        f"/api/v1/practice/attempts/{attempt.id}/export?format=docx",
        headers=headers,
    )
    assert res_docx.status_code == 200
    assert res_docx.content.startswith(b"PK\x03\x04")
    docx_txt, doc = _extract_docx_all_text(res_docx.content)
    assert "Mai Thị Lành" in docx_txt
    assert "8.5 / 10.0" in docx_txt
    assert "bai_lam_tu_luan.pdf" in docx_txt
    assert "Đề xuất 2 kỹ thuật chọn chốt" in docx_txt
    assert len(doc.tables) >= 3


@pytest.mark.asyncio
async def test_export_authorization_and_validation_errors(
    export_test_env: dict[str, Any],
) -> None:
    client: AsyncClient = export_test_env["client"]
    headers_a = {"Authorization": f"Bearer {export_test_env['token_a']}"}
    headers_b = {"Authorization": f"Bearer {export_test_env['token_b']}"}
    ch1_bank = export_test_env["ch1_bank"]
    empty_bank = export_test_env["empty_bank"]
    graded_attempt = export_test_env["graded_attempt"]
    in_progress_attempt = export_test_env["in_progress_attempt"]

    # 1. Unauthenticated -> 401
    r_unauth = await client.get(f"/api/v1/question-banks/{ch1_bank.id}/export")
    assert r_unauth.status_code == 401

    # 2. Cross-tenant isolation: Student B cannot export Student A's bank or attempt -> 404
    r_cross_bank = await client.get(
        f"/api/v1/question-banks/{ch1_bank.id}/export?format=pdf",
        headers=headers_b,
    )
    assert r_cross_bank.status_code == 404

    r_cross_att = await client.get(
        f"/api/v1/practice/attempts/{graded_attempt.id}/export?format=docx",
        headers=headers_b,
    )
    assert r_cross_att.status_code == 404

    # 3. Empty bank -> 400
    r_empty = await client.get(
        f"/api/v1/question-banks/{empty_bank.id}/export?format=pdf",
        headers=headers_a,
    )
    assert r_empty.status_code == 400

    # 4. Ungraded (in_progress) attempt -> 409 Conflict
    r_ungraded = await client.get(
        f"/api/v1/practice/attempts/{in_progress_attempt.id}/export?format=pdf",
        headers=headers_a,
    )
    assert r_ungraded.status_code == 409

    # 5. Invalid format or mode -> 422
    r_bad_fmt = await client.get(
        f"/api/v1/question-banks/{ch1_bank.id}/export?format=xlsx&mode=questions_only",
        headers=headers_a,
    )
    assert r_bad_fmt.status_code == 422

    r_bad_mode = await client.get(
        f"/api/v1/question-banks/{ch1_bank.id}/export?format=pdf&mode=cheat_sheet",
        headers=headers_a,
    )
    assert r_bad_mode.status_code == 422

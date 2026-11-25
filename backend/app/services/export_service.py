"""Exam & Practice Attempt Export Service (PDF & DOCX, 0 AI tokens).

Adheres strictly to EduSense Invariants:
- Invariant 2: Router -> Service -> Repository layering. Routers never touch repositories.
- Invariant 4: Zero direct or indirect Gemini calls (deterministic document generation).
- Invariant 6: Strict tenant isolation (enforces user_id ownership on QuestionBank and PracticeAttempt).
"""

from __future__ import annotations

import math
import re
import unicodedata
import urllib.parse
import uuid
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends

from app.repositories.course_repo import CourseRepository, get_course_repo
from app.repositories.practice_repo import PracticeRepository, get_practice_repo
from app.repositories.question_repo import QuestionRepository, get_question_repo
from app.services.exporters.clo_resolver import resolve_question_clos
from app.services.exporters.docx_exporter import DocxExporter
from app.services.exporters.models import (
    ExportDocumentPayload,
    ExportFormat,
    ExportMode,
    ExportQuestionData,
    ExportRubricItem,
)
from app.services.exporters.pdf_exporter import PdfExporter
from app.services.grading_service import AttemptNotFoundError
from app.services.practice_service import ExamLockedError
from app.services.question_generation_service import QuestionBankNotFoundError

PDF_MEDIA_TYPE = "application/pdf"
DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

_QUESTION_TYPE_ORDER: dict[str, int] = {
    "multiple_choice": 0,
    "short_answer": 1,
    "essay": 2,
}


class ExportServiceError(Exception):
    """Base exception for exam/attempt export operations."""


class EmptyQuestionBankExportError(ExportServiceError):
    """Raised when attempting to export a question bank that contains 0 questions."""


class AttemptNotReadyForExportError(ExportServiceError):
    """Raised when attempting to export a practice attempt that has not finished grading."""


@dataclass(slots=True)
class ExportedFileResult:
    """Binary file result with HTTP headers ready for FastAPI Response."""

    content: bytes
    media_type: str
    ascii_filename: str
    utf8_filename: str

    @property
    def content_disposition(self) -> str:
        """Build RFC 5987-compliant Content-Disposition header safe for Latin-1 HTTP headers."""
        encoded_utf8 = urllib.parse.quote(self.utf8_filename, safe="")
        return f'attachment; filename="{self.ascii_filename}"; filename*=UTF-8\'\'{encoded_utf8}'


def _slugify_ascii(text: str, fallback: str = "bai-on-tap") -> str:
    """Convert Vietnamese/Unicode title into clean ASCII filename slug."""
    if not text or not text.strip():
        return fallback
    replaced = text.replace("đ", "d").replace("Đ", "D")
    decomposed = unicodedata.normalize("NFKD", replaced)
    ascii_only = decomposed.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^A-Za-z0-9]+", "-", ascii_only).strip("-")
    return slug[:72] if slug else fallback


def _sanitize_utf8_filename_stem(text: str, fallback: str = "Bai_on_tap") -> str:
    """Sanitize UTF-8 filename stem removing OS-reserved path characters."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", (text or "").strip())
    cleaned = re.sub(r"\s+", "_", cleaned).strip("._ ")
    return cleaned[:80] if cleaned else fallback


def _resolve_bank_category_badge(bank: Any) -> tuple[str, int]:
    """Determine localized Vietnamese document category badge and suggested duration (minutes)."""
    preset = (getattr(bank, "preset_type", None) or "").lower()
    btype = (getattr(bank, "bank_type", None) or "").lower()
    name_low = (getattr(bank, "name", None) or "").lower()

    if preset == "midterm":
        return "Bài thi thử Giữa kỳ", 45
    if preset == "final" and btype != "consolidated":
        return "Bài thi thử Cuối kỳ", 60
    if (
        preset in ("weak_chapter", "weak_review")
        or btype in ("weak_chapter", "weak_review")
        or "chương yếu" in name_low
        or "cá nhân hóa" in name_low
    ):
        return "Bộ đề cá nhân hóa chương yếu", 30
    if preset == "chapter_review" or btype == "chapter":
        return "Bài ôn tập theo chương", 25
    return "Bộ đề ôn tập cá nhân hóa", 30


def _extract_options_list(raw_options: Any) -> list[str]:
    if not isinstance(raw_options, list):
        return []
    out: list[str] = []
    for opt in raw_options:
        if isinstance(opt, str):
            out.append(opt)
        elif isinstance(opt, dict):
            val = opt.get("text") or opt.get("label") or opt.get("value")
            out.append(str(val) if val is not None else str(opt))
        elif opt is not None:
            out.append(str(opt))
    return out


def _extract_rubric_items(raw_rubric: Any) -> list[ExportRubricItem]:
    if not isinstance(raw_rubric, list):
        return []
    items: list[ExportRubricItem] = []
    for row in raw_rubric:
        if isinstance(row, dict):
            c_name = str(row.get("criterion_name") or row.get("name") or "Tiêu chí đánh giá")
            try:
                awarded = float(row.get("awarded_points", 0.0) or 0.0)
            except (TypeError, ValueError):
                awarded = 0.0
            try:
                max_pts = float(row.get("max_points", 0.0) or 0.0)
            except (TypeError, ValueError):
                max_pts = 0.0
            comment = str(row.get("comment") or "")
            items.append(
                ExportRubricItem(
                    criterion_name=c_name,
                    awarded_points=awarded,
                    max_points=max_pts,
                    comment=comment,
                )
            )
    return items


class ExportService:
    """Coordinates authorization, exam-unlock checks, CLO resolution, and PDF/DOCX rendering."""

    def __init__(
        self,
        question_repo: QuestionRepository,
        practice_repo: PracticeRepository,
        course_repo: CourseRepository | None = None,
        pdf_exporter: PdfExporter | None = None,
        docx_exporter: DocxExporter | None = None,
    ) -> None:
        self.question_repo = question_repo
        self.practice_repo = practice_repo
        self.course_repo = course_repo
        self.pdf_exporter = pdf_exporter or PdfExporter()
        self.docx_exporter = docx_exporter or DocxExporter()

    async def _ensure_exam_unlocked(self, user_id: uuid.UUID, bank: Any) -> None:
        """Enforce prerequisite chapter completion lock on Midterm and Final exam banks."""
        preset_type = getattr(bank, "preset_type", None)
        bank_type = getattr(bank, "bank_type", None)
        course_id = getattr(bank, "course_id", None)
        if (
            preset_type not in ("midterm", "final")
            or bank_type == "consolidated"
            or course_id is None
            or not hasattr(self.question_repo, "list_banks")
            or not hasattr(self.practice_repo, "list_attempts")
        ):
            return

        listed_banks = await self.question_repo.list_banks(
            user_id=user_id, course_id=course_id, limit=200
        )
        course_banks = listed_banks[0] if isinstance(listed_banks, tuple) else []
        if not isinstance(course_banks, list):
            return

        chapter_banks = [
            b
            for b in course_banks
            if getattr(b, "preset_type", None) == "chapter_review"
            or getattr(b, "bank_type", None) == "chapter"
        ]
        n_chapters = len(chapter_banks)
        if n_chapters == 0:
            return

        listed_attempts = await self.practice_repo.list_attempts(user_id=user_id, skip=0, limit=500)
        attempts = listed_attempts[0] if isinstance(listed_attempts, tuple) else []
        completed_bank_ids = {
            getattr(a, "question_bank_id", None)
            for a in (attempts if isinstance(attempts, list) else [])
            if getattr(a, "status", None) in ("submitted", "grading", "graded")
        }
        chapter_bank_ids = {b.id for b in chapter_banks}
        completed_count = len(chapter_bank_ids & completed_bank_ids)

        if preset_type == "midterm":
            required = math.ceil(n_chapters / 2)
            if completed_count < required:
                raise ExamLockedError(
                    f"Đề thi Giữa kỳ đang bị khóa. Bạn cần hoàn thành {required}/{n_chapters} "
                    f"bài tập chương trước khi xuất đề (hiện tại: {completed_count}/{required})."
                )
        elif preset_type == "final" and completed_count < n_chapters:
            raise ExamLockedError(
                f"Đề thi Cuối kỳ đang bị khóa. Bạn cần hoàn thành toàn bộ {n_chapters} "
                f"bài tập chương trước khi xuất đề (hiện tại: {completed_count}/{n_chapters})."
            )

    async def _resolve_course_for_bank(self, user_id: uuid.UUID, bank: Any) -> Any | None:
        loaded_course = getattr(bank, "course", None)
        if loaded_course is not None:
            return loaded_course
        course_id = getattr(bank, "course_id", None)
        if course_id is not None and self.course_repo is not None:
            return await self.course_repo.get_by_id_and_user(course_id=course_id, user_id=user_id)
        return None

    async def export_question_bank(
        self,
        user_id: uuid.UUID,
        bank_id: uuid.UUID,
        export_format: ExportFormat = "pdf",
        mode: ExportMode = "questions_only",
    ) -> ExportedFileResult:
        """Export a question bank (chapter quiz, weak-chapter set, midterm, final) to PDF or DOCX."""
        bank = await self.question_repo.get_bank(user_id=user_id, bank_id=bank_id)
        if bank is None:
            raise QuestionBankNotFoundError(f"Question bank {bank_id} not found.")

        await self._ensure_exam_unlocked(user_id=user_id, bank=bank)

        raw_effective = getattr(bank, "effective_questions", None)
        raw_questions = (
            list(raw_effective)
            if isinstance(raw_effective, list) and raw_effective
            else list(getattr(bank, "questions", None) or [])
        )
        if not raw_questions:
            raise EmptyQuestionBankExportError("Bộ đề chưa có câu hỏi nào để xuất tệp.")

        sorted_questions = sorted(
            raw_questions,
            key=lambda q: _QUESTION_TYPE_ORDER.get(str(getattr(q, "question_type", "")), 99),
        )

        course = await self._resolve_course_for_bank(user_id=user_id, bank=bank)
        doc_obj = getattr(bank, "document", None)
        default_doc_name = (
            getattr(doc_obj, "original_file_name", None) or getattr(doc_obj, "title", None)
            if doc_obj is not None
            else None
        )

        category_badge, base_minutes = _resolve_bank_category_badge(bank)
        suggested_minutes = max(base_minutes, len(sorted_questions) * 2)

        export_questions: list[ExportQuestionData] = []
        seen_clos: list[str] = []

        for idx, q in enumerate(sorted_questions, start=1):
            clos = resolve_question_clos(q, course=course, fallback_index=idx - 1) if mode == "with_answers" else []
            for c in clos:
                if c not in seen_clos:
                    seen_clos.append(c)

            raw_meta = getattr(q, "citation_metadata", None)
            meta = raw_meta if isinstance(raw_meta, dict) else {}
            doc_name = meta.get("document_name") or default_doc_name
            page_num = meta.get("page_number")
            quote_snip = meta.get("quote_snippet")

            export_questions.append(
                ExportQuestionData(
                    index=idx,
                    question_type=str(getattr(q, "question_type", "multiple_choice")),
                    content=str(getattr(q, "content", "")),
                    options=_extract_options_list(getattr(q, "options", None)),
                    correct_answer=getattr(q, "correct_answer", None) if mode == "with_answers" else None,
                    explanation=getattr(q, "explanation", None) if mode == "with_answers" else None,
                    difficulty=str(getattr(q, "difficulty", "medium") or "medium"),
                    taxonomy_level=getattr(q, "taxonomy_level", None),
                    chapter_index=getattr(q, "chapter_index", None),
                    chapter_name=getattr(q, "chapter_name", None),
                    clo_codes=clos,
                    document_name=doc_name if mode == "with_answers" else None,
                    page_number=page_num if mode == "with_answers" else None,
                    quote_snippet=quote_snip if mode == "with_answers" else None,
                )
            )

        ch_idx = getattr(bank, "chapter_index", None)
        ch_name = getattr(bank, "chapter_name", None)
        chapter_label = (
            f"Chương {ch_idx}: {ch_name}"
            if ch_idx and ch_name
            else (f"Chương {ch_idx}" if ch_idx else ch_name)
        )

        payload = ExportDocumentPayload(
            export_kind="question_bank",
            mode=mode,
            title=str(getattr(bank, "name", "Đề ôn tập EduSense")),
            category_badge=category_badge,
            course_name=getattr(course, "name", None) if course is not None else None,
            course_code=getattr(course, "course_code", None) if course is not None else None,
            chapter_label=chapter_label,
            description=getattr(bank, "description", None),
            all_clo_codes=seen_clos,
            suggested_minutes=suggested_minutes,
            questions=export_questions,
        )

        suffix = "Kem-dap-an" if mode == "with_answers" else "De-bai"
        ext = "pdf" if export_format == "pdf" else "docx"
        ascii_name = f"{_slugify_ascii(payload.title)}_{suffix}.{ext}"
        utf8_name = f"{_sanitize_utf8_filename_stem(payload.title)}_{suffix}.{ext}"

        return self._render_to_file_result(payload, export_format, ascii_name, utf8_name)

    async def export_attempt_review(
        self,
        user_id: uuid.UUID,
        attempt_id: uuid.UUID,
        export_format: ExportFormat = "pdf",
        student_name: str | None = None,
    ) -> ExportedFileResult:
        """Export a completed/graded student practice attempt with scores, AI feedback, and rubric."""
        attempt = await self.practice_repo.get_attempt(user_id=user_id, attempt_id=attempt_id)
        if attempt is None:
            raise AttemptNotFoundError(f"Practice attempt {attempt_id} not found.")

        status_val = str(getattr(attempt, "status", "in_progress") or "in_progress")
        graded_at = getattr(attempt, "graded_at", None)
        if status_val not in ("graded", "submitted") and graded_at is None:
            raise AttemptNotReadyForExportError(
                f"Lượt làm bài đang ở trạng thái '{status_val}', chỉ có thể xuất bản xem lại sau khi đã nộp và chấm điểm."
            )

        bank = getattr(attempt, "bank", None)
        if bank is None or not (
            getattr(bank, "effective_questions", None) or getattr(bank, "questions", None)
        ):
            bank = await self.question_repo.get_bank(
                user_id=user_id, bank_id=attempt.question_bank_id
            )

        raw_effective = getattr(bank, "effective_questions", None) if bank is not None else None
        raw_questions = (
            list(raw_effective)
            if isinstance(raw_effective, list) and raw_effective
            else list(getattr(bank, "questions", None) or [])
        )

        sorted_questions = sorted(
            raw_questions,
            key=lambda q: _QUESTION_TYPE_ORDER.get(str(getattr(q, "question_type", "")), 99),
        )

        course = await self._resolve_course_for_bank(user_id=user_id, bank=bank) if bank is not None else None
        doc_obj = getattr(bank, "document", None) if bank is not None else None
        default_doc_name = (
            getattr(doc_obj, "original_file_name", None) or getattr(doc_obj, "title", None)
            if doc_obj is not None
            else None
        )

        results_by_qid: dict[uuid.UUID, Any] = {
            r.question_id: r for r in (getattr(attempt, "results", None) or [])
        }
        files_by_qid: dict[uuid.UUID, list[str]] = {}
        for af in getattr(attempt, "files", None) or []:
            q_id = getattr(af, "question_id", None)
            fname = getattr(af, "file_name", None)
            if q_id is not None and fname:
                files_by_qid.setdefault(q_id, []).append(str(fname))

        export_questions: list[ExportQuestionData] = []
        seen_clos: list[str] = []

        # Fallback if bank questions were emptied after attempt
        if not sorted_questions and results_by_qid:
            for idx, r in enumerate(attempt.results, start=1):
                q_obj = getattr(r, "question", None)
                clos = resolve_question_clos(q_obj or r, course=course, fallback_index=idx - 1)
                for c in clos:
                    if c not in seen_clos:
                        seen_clos.append(c)
                export_questions.append(
                    ExportQuestionData(
                        index=idx,
                        question_type=str(getattr(q_obj, "question_type", "essay") if q_obj else "essay"),
                        content=str(getattr(q_obj, "content", "") if q_obj else ""),
                        options=_extract_options_list(getattr(q_obj, "options", None)) if q_obj else [],
                        correct_answer=getattr(q_obj, "correct_answer", None) if q_obj else None,
                        explanation=getattr(q_obj, "explanation", None) if q_obj else None,
                        clo_codes=clos,
                        student_answer=getattr(r, "answer_text", None),
                        submitted_files=files_by_qid.get(r.question_id, []),
                        awarded_score=float(r.score) if r.score is not None else 0.0,
                        max_score=float(r.max_score) if r.max_score is not None else 1.0,
                        ai_feedback=getattr(r, "feedback", None),
                        ai_rationale=getattr(r, "rationale", None),
                        reference_answer=getattr(r, "reference_answer", None),
                        rubric_items=_extract_rubric_items(getattr(r, "rubric_breakdown", None)),
                    )
                )
        else:
            q_count = max(1, len(sorted_questions))
            default_max = round(float(getattr(attempt, "max_score", 10.0) or 10.0) / q_count, 2)
            for idx, q in enumerate(sorted_questions, start=1):
                r_item = results_by_qid.get(q.id)
                clos = resolve_question_clos(q, course=course, fallback_index=idx - 1)
                for c in clos:
                    if c not in seen_clos:
                        seen_clos.append(c)

                raw_meta = getattr(q, "citation_metadata", None)
                meta = raw_meta if isinstance(raw_meta, dict) else {}

                export_questions.append(
                    ExportQuestionData(
                        index=idx,
                        question_type=str(getattr(q, "question_type", "multiple_choice")),
                        content=str(getattr(q, "content", "")),
                        options=_extract_options_list(getattr(q, "options", None)),
                        correct_answer=getattr(q, "correct_answer", None),
                        explanation=getattr(q, "explanation", None),
                        difficulty=str(getattr(q, "difficulty", "medium") or "medium"),
                        taxonomy_level=getattr(q, "taxonomy_level", None),
                        chapter_index=getattr(q, "chapter_index", None),
                        chapter_name=getattr(q, "chapter_name", None),
                        clo_codes=clos,
                        document_name=meta.get("document_name") or default_doc_name,
                        page_number=meta.get("page_number"),
                        quote_snippet=meta.get("quote_snippet"),
                        student_answer=getattr(r_item, "answer_text", None) if r_item else None,
                        submitted_files=files_by_qid.get(q.id, []),
                        awarded_score=(
                            float(r_item.score)
                            if r_item is not None and getattr(r_item, "score", None) is not None
                            else 0.0
                        ),
                        max_score=(
                            float(r_item.max_score)
                            if r_item is not None and getattr(r_item, "max_score", None) is not None
                            else default_max
                        ),
                        ai_feedback=getattr(r_item, "feedback", None) if r_item else None,
                        ai_rationale=getattr(r_item, "rationale", None) if r_item else None,
                        reference_answer=getattr(r_item, "reference_answer", None) if r_item else None,
                        rubric_items=(
                            _extract_rubric_items(getattr(r_item, "rubric_breakdown", None))
                            if r_item is not None
                            else []
                        ),
                    )
                )

        bank_title = str(getattr(bank, "name", None) or "Bài luyện tập EduSense")
        raw_total = attempt.total_score
        tot_score = float(raw_total) if raw_total is not None else None
        max_sc = float(getattr(attempt, "max_score", None) or 10.0)
        pct = round((tot_score / max_sc) * 100, 2) if tot_score is not None and max_sc > 0 else None

        payload = ExportDocumentPayload(
            export_kind="attempt_review",
            mode="with_answers",
            title=f"Bản xem lại bài làm: {bank_title}",
            category_badge="Bản xem lại bài đã làm",
            course_name=getattr(course, "name", None) if course is not None else None,
            course_code=getattr(course, "course_code", None) if course is not None else None,
            student_name=student_name,
            submitted_at=getattr(attempt, "submitted_at", None) or graded_at,
            graded_at=graded_at,
            status_label="Đã chấm điểm" if status_val == "graded" or graded_at else "Đã nộp bài",
            total_score=tot_score,
            max_score=max_sc,
            percentage=pct,
            all_clo_codes=seen_clos,
            questions=export_questions,
        )

        ext = "pdf" if export_format == "pdf" else "docx"
        ascii_name = f"Xem-lai_{_slugify_ascii(bank_title)}.{ext}"
        utf8_name = f"Xem_lai_{_sanitize_utf8_filename_stem(bank_title)}.{ext}"

        return self._render_to_file_result(payload, export_format, ascii_name, utf8_name)

    def _render_to_file_result(
        self,
        payload: ExportDocumentPayload,
        export_format: ExportFormat,
        ascii_filename: str,
        utf8_filename: str,
    ) -> ExportedFileResult:
        if export_format == "docx":
            data = self.docx_exporter.render(payload)
            return ExportedFileResult(
                content=data,
                media_type=DOCX_MEDIA_TYPE,
                ascii_filename=ascii_filename,
                utf8_filename=utf8_filename,
            )
        data = self.pdf_exporter.render(payload)
        return ExportedFileResult(
            content=data,
            media_type=PDF_MEDIA_TYPE,
            ascii_filename=ascii_filename,
            utf8_filename=utf8_filename,
        )


def get_export_service(
    question_repo: Annotated[QuestionRepository, Depends(get_question_repo)],
    practice_repo: Annotated[PracticeRepository, Depends(get_practice_repo)],
    course_repo: Annotated[CourseRepository, Depends(get_course_repo)],
) -> ExportService:
    """FastAPI dependency provider for ExportService."""
    return ExportService(
        question_repo=question_repo,
        practice_repo=practice_repo,
        course_repo=course_repo,
    )

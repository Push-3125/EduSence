"""Practice Attempts and Score Tracking Service (TASK-M5-04 / US 2.15).

Adheres strictly to EduSense Invariants:
- Invariant 2: Router -> Service -> Repository layering.
- Invariant 6: Strict tenant isolation. Every attempt and score query filters by user_id.
- Invariant 11: Delegates subjective/essay grading to GradingService.
"""

from __future__ import annotations

import logging
import math
import uuid
from datetime import datetime
from pathlib import Path
from typing import Annotated, cast

from fastapi import Depends
from pydantic import BaseModel, ConfigDict, Field

from app.clients.storage_client import MinIOStorageClient, get_storage_client
from app.repositories.clo_repo import CLORepository, get_clo_repo
from app.repositories.practice_repo import (
    PracticeAttempt,
    PracticeRepository,
    get_practice_repo,
)
from app.repositories.question_repo import (
    Question,
    QuestionRepository,
    get_question_repo,
)
from app.services.grading_service import (
    AnswerResultDTO,
    AnswerSubmissionDTO,
    AttemptAlreadyGradedError,
    AttemptFileDTO,
    AttemptNotFoundError,
    AttemptResultDTO,
    GradingService,
    InvalidSubmissionError,
    PracticeAttemptStatus,
    QuestionBankNotFoundError,
    QuotaExceededError,
    QuotaServiceUnavailableError,
    get_grading_service,
)
from app.services.question_generation_service import PracticeQuestionDTO

logger = logging.getLogger("edusense.services.practice")

__all__ = [
    "ALLOWED_ATTEMPT_EXTENSIONS",
    "MAX_ATTEMPT_FILE_SIZE_BYTES",
    "MAX_FILES_PER_QUESTION",
    "AnswerResultDTO",
    "AnswerSubmissionDTO",
    "AttemptAlreadyGradedError",
    "AttemptDetailDTO",
    "AttemptFileDTO",
    "AttemptFileError",
    "AttemptFileNotFoundError",
    "AttemptNotFoundError",
    "AttemptNotInProgressError",
    "AttemptResultDTO",
    "BankStatisticsDTO",
    "ExamLockedError",
    "FileLimitExceededError",
    "FileTooLargeError",
    "InvalidSubmissionError",
    "PracticeQuestionDTO",
    "PracticeService",
    "QuestionBankNotFoundError",
    "QuotaExceededError",
    "QuotaServiceUnavailableError",
    "StartAttemptDTO",
    "UnsupportedFileTypeError",
    "get_practice_service",
    "validate_attempt_file_payload",
]


MAX_ATTEMPT_FILE_SIZE_BYTES: int = 20 * 1024 * 1024  # 20 MB
MAX_FILES_PER_QUESTION: int = 3

ALLOWED_ATTEMPT_EXTENSIONS: dict[str, str] = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".py": "text/x-python",
    ".java": "text/x-java-source",
    ".c": "text/x-c",
    ".cpp": "text/x-c++",
    ".js": "text/javascript",
    ".ts": "text/typescript",
    ".html": "text/html",
    ".css": "text/css",
    ".sql": "application/sql",
    ".sh": "application/x-sh",
    ".json": "application/json",
}


class AttemptFileError(Exception):
    """Base exception for attempt file operations."""


class UnsupportedFileTypeError(AttemptFileError):
    """Raised when file extension or MIME type is not permitted."""


class FileTooLargeError(AttemptFileError):
    """Raised when uploaded file exceeds 20 MB size limit."""


class FileLimitExceededError(AttemptFileError):
    """Raised when attempting to attach more than 3 files to a question."""


class AttemptNotInProgressError(AttemptFileError):
    """Raised when attempting to add or remove files on a non-in_progress attempt."""


class AttemptFileNotFoundError(AttemptFileError):
    """Raised when requested attempt file does not exist or user lacks ownership."""


class ExamLockedError(Exception):
    """Raised when student attempts to start a locked midterm or final exam."""


def validate_attempt_file_payload(
    filename: str,
    file_bytes: bytes,
    raw_content_type: str | None = None,
) -> str:
    """Validate file extension, size and authentic binary magic bytes.

    Args:
        filename: Name of uploaded file.
        file_bytes: Raw binary content.
        raw_content_type: Optional Content-Type header from request.

    Returns:
        Verified canonical MIME type string.

    Raises:
        InvalidSubmissionError: If file is empty.
        FileTooLargeError: If file exceeds 20 MB.
        UnsupportedFileTypeError: If extension or real magic header is invalid.
    """
    if not file_bytes:
        raise InvalidSubmissionError("Tệp tin rỗng (0 bytes).")
    if len(file_bytes) > MAX_ATTEMPT_FILE_SIZE_BYTES:
        raise FileTooLargeError(
            f"Kích thước tệp vượt quá giới hạn cho phép 20 MB ({len(file_bytes)} bytes)."
        )

    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_ATTEMPT_EXTENSIONS:
        raise UnsupportedFileTypeError(
            f"Định dạng tệp '{ext}' không được hỗ trợ. Các định dạng cho phép: PDF (.pdf), Word (.docx), Ảnh (.png, .jpg, .jpeg), Text/Markdown (.txt, .md), và mã nguồn thông dụng."
        )

    expected_mime = ALLOWED_ATTEMPT_EXTENSIONS[ext]

    # Inspect genuine binary magic bytes
    if ext == ".pdf":
        if not file_bytes.startswith(b"%PDF-"):
            raise UnsupportedFileTypeError("Nội dung tệp không phải định dạng PDF hợp lệ.")
        return "application/pdf"
    elif ext == ".png":
        if not file_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            raise UnsupportedFileTypeError("Nội dung tệp không phải định dạng PNG hợp lệ.")
        return "image/png"
    elif ext in (".jpg", ".jpeg"):
        if not (file_bytes.startswith(b"\xff\xd8\xff") or file_bytes[:2] == b"\xff\xd8"):
            raise UnsupportedFileTypeError("Nội dung tệp không phải định dạng JPEG hợp lệ.")
        return "image/jpeg"
    elif ext == ".docx":
        if not file_bytes.startswith(b"PK\x03\x04"):
            raise UnsupportedFileTypeError("Nội dung tệp không phải định dạng DOCX hợp lệ.")
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    else:
        # Plain text, markdown, or source code
        if b"\x00" in file_bytes:
            raise UnsupportedFileTypeError(f"Tệp nhị phân không được phép cho đuôi văn bản '{ext}'.")
        try:
            file_bytes.decode("utf-8")
        except UnicodeDecodeError:
            try:
                file_bytes.decode("latin-1")
            except Exception:
                raise UnsupportedFileTypeError(f"Nội dung tệp không đúng định dạng văn bản cho '{ext}'.")
        return expected_mime


# ---------------------------------------------------------------------------
# Domain Data Transfer Objects (DTOs)
# ---------------------------------------------------------------------------


class StartAttemptDTO(BaseModel):
    """DTO representing a newly initialized practice attempt."""

    model_config = ConfigDict(from_attributes=True)

    attempt_id: uuid.UUID
    bank_id: uuid.UUID
    bank_name: str
    status: str
    started_at: datetime
    max_score: float
    question_count: int


class AttemptDetailDTO(BaseModel):
    """DTO representing detailed practice attempt with questions and graded results."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    bank_id: uuid.UUID
    bank_name: str
    status: PracticeAttemptStatus
    total_score: float | None = None
    max_score: float
    percentage: float | None = None
    started_at: datetime
    updated_at: datetime | None = None
    submitted_at: datetime | None = None
    graded_at: datetime | None = None
    questions: list[PracticeQuestionDTO] = Field(default_factory=list)
    results: list[AnswerResultDTO] = Field(default_factory=list)
    files: list[AttemptFileDTO] = Field(default_factory=list)

    @classmethod
    def from_orm_model(
        cls, obj: PracticeAttempt, bank_name: str | None = None
    ) -> AttemptDetailDTO:
        """Create AttemptDetailDTO from PracticeAttempt ORM model."""
        resolved_bank_name = bank_name or (
            obj.bank.name if getattr(obj, "bank", None) else ""
        )
        raw_effective = getattr(obj.bank, "effective_questions", None) if getattr(obj, "bank", None) else None
        if isinstance(raw_effective, list):
            bank_questions = raw_effective
        elif getattr(obj, "bank", None) and getattr(obj.bank, "questions", None):
            bank_questions = list(obj.bank.questions)
        else:
            bank_questions = []
        practice_questions = [
            PracticeQuestionDTO.from_orm(q) for q in bank_questions
        ]

        raw_files = getattr(obj, "files", None) or []
        attempt_files = [
            AttemptFileDTO(
                id=f.id,
                attempt_id=f.attempt_id,
                question_id=f.question_id,
                user_id=f.user_id,
                file_name=f.file_name,
                file_type=f.file_type,
                file_size_bytes=f.file_size_bytes,
                created_at=f.created_at,
                download_url=f"/api/v1/practice/attempts/{f.attempt_id}/files/{f.id}/download",
            )
            for f in raw_files
        ]
        files_by_q: dict[uuid.UUID, list[AttemptFileDTO]] = {}
        for af in attempt_files:
            files_by_q.setdefault(af.question_id, []).append(af)

        raw_results = getattr(obj, "results", None) or []
        if obj.status == "in_progress" and bank_questions:
            saved_by_q = {r.question_id: r for r in raw_results}
            q_cnt = len(bank_questions)
            max_per_q = (
                round(float(obj.max_score or 10.0) / q_cnt, 2)
                if q_cnt > 0
                else 0.0
            )
            results = []
            for q in bank_questions:
                saved = saved_by_q.get(q.id)
                if saved is not None:
                    results.append(
                        AnswerResultDTO.from_orm_model(
                            saved, files=files_by_q.get(q.id, [])
                        )
                    )
                else:
                    results.append(
                        AnswerResultDTO(
                            id=uuid.uuid4(),
                            attempt_id=obj.id,
                            question_id=q.id,
                            question_type=q.question_type,
                            question_content=q.content,
                            answer_text=None,
                            score=None,
                            max_score=max_per_q,
                            feedback=None,
                            rationale=None,
                            rubric_breakdown=None,
                            reference_answer=None,
                            grader_model=None,
                            graded_at=None,
                            files=files_by_q.get(q.id, []),
                        )
                    )
        elif raw_results:
            results = [
                AnswerResultDTO.from_orm_model(r, files=files_by_q.get(r.question_id, []))
                for r in raw_results
            ]
        elif bank_questions:
            q_cnt = len(bank_questions)
            max_per_q = (
                round(float(obj.max_score or 10.0) / q_cnt, 2)
                if q_cnt > 0
                else 0.0
            )
            results = [
                AnswerResultDTO(
                    id=uuid.uuid4(),
                    attempt_id=obj.id,
                    question_id=q.id,
                    question_type=q.question_type,
                    question_content=q.content,
                    answer_text=None,
                    score=None,
                    max_score=max_per_q,
                    feedback=None,
                    rationale=None,
                    rubric_breakdown=None,
                    reference_answer=None,
                    grader_model=None,
                    graded_at=None,
                    files=files_by_q.get(q.id, []),
                )
                for q in bank_questions
            ]
        else:
            results = []

        tot = float(obj.total_score) if obj.total_score is not None else None
        mx = float(obj.max_score) if obj.max_score is not None else 10.0
        pct = (
            round((tot / mx) * 100, 2)
            if tot is not None and mx > 0
            else None
        )
        return cls(
            id=obj.id,
            user_id=obj.user_id,
            bank_id=obj.question_bank_id,
            bank_name=resolved_bank_name,
            status=cast(PracticeAttemptStatus, obj.status),
            total_score=tot,
            max_score=mx,
            percentage=pct,
            started_at=obj.started_at,
            updated_at=getattr(obj, "updated_at", None),
            submitted_at=obj.submitted_at,
            graded_at=obj.graded_at,
            questions=practice_questions,
            results=results,
            files=attempt_files,
        )


class BankStatisticsDTO(BaseModel):
    """DTO representing aggregate performance metrics for a question bank."""

    model_config = ConfigDict(from_attributes=True)

    bank_id: uuid.UUID
    total_attempts: int
    completed_attempts: int
    average_score: float
    highest_score: float
    max_possible_score: float


# ---------------------------------------------------------------------------
# Practice Service Implementation
# ---------------------------------------------------------------------------


class PracticeService:
    """Service handling practice attempt lifecycles and student score analytics."""

    def __init__(
        self,
        practice_repo: PracticeRepository,
        question_repo: QuestionRepository,
        grading_service: GradingService,
        storage_client: MinIOStorageClient | None = None,
        clo_repo: CLORepository | None = None,
    ) -> None:
        self.practice_repo = practice_repo
        self.question_repo = question_repo
        self.grading_service = grading_service
        self.storage_client = storage_client or get_storage_client()
        self.clo_repo = clo_repo

    async def start_attempt(
        self,
        user_id: uuid.UUID,
        bank_id: uuid.UUID,
        resume_in_progress: bool = False,
    ) -> StartAttemptDTO:
        """Start a new practice attempt (or resume an existing in_progress attempt) on a question bank.

        Args:
            user_id: Authenticated student UUID (strict tenant isolation).
            bank_id: Target question bank UUID.
            resume_in_progress: When True, return the latest in_progress attempt if one exists.

        Returns:
            StartAttemptDTO containing attempt metadata.

        Raises:
            QuestionBankNotFoundError: If target question bank is not owned by user.
        """
        bank = await self.question_repo.get_bank(user_id=user_id, bank_id=bank_id)
        if bank is None:
            raise QuestionBankNotFoundError(f"Question bank {bank_id} not found.")

        preset_type = getattr(bank, "preset_type", None)
        bank_type = getattr(bank, "bank_type", None)
        course_id = getattr(bank, "course_id", None)
        if (
            preset_type in ("midterm", "final")
            and bank_type != "consolidated"
            and course_id is not None
            and hasattr(self.question_repo, "list_banks")
            and hasattr(self.practice_repo, "list_attempts")
        ):
            listed_banks = await self.question_repo.list_banks(
                user_id=user_id, course_id=course_id, limit=200
            )
            course_banks = listed_banks[0] if isinstance(listed_banks, tuple) else []
            if isinstance(course_banks, list):
                chapter_banks = [
                    b
                    for b in course_banks
                    if getattr(b, "preset_type", None) == "chapter_review"
                    or getattr(b, "bank_type", None) == "chapter"
                ]
                n_chapters = len(chapter_banks)
                if n_chapters > 0:
                    listed_attempts = await self.practice_repo.list_attempts(
                        user_id=user_id, skip=0, limit=500
                    )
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
                                f"bài tập chương trước khi làm bài (hiện tại: {completed_count}/{required})."
                            )
                    elif preset_type == "final" and completed_count < n_chapters:
                        raise ExamLockedError(
                            f"Đề thi Cuối kỳ đang bị khóa. Bạn cần hoàn thành toàn bộ {n_chapters} "
                            f"bài tập chương trước khi làm bài (hiện tại: {completed_count}/{n_chapters})."
                        )

        raw_effective = getattr(bank, "effective_questions", None)
        if isinstance(raw_effective, list):
            q_count = len(raw_effective)
        else:
            q_count = len(bank.questions) if getattr(bank, "questions", None) else 0

        existing_attempt: PracticeAttempt | None = None
        if resume_in_progress:
            if hasattr(self.practice_repo, "get_latest_in_progress_attempt"):
                existing_attempt = await self.practice_repo.get_latest_in_progress_attempt(
                    user_id=user_id,
                    bank_id=bank_id,
                )
            elif hasattr(self.practice_repo, "list_attempts"):
                listed = await self.practice_repo.list_attempts(
                    user_id=user_id, bank_id=bank_id, skip=0, limit=50
                )
                candidates = listed[0] if isinstance(listed, tuple) else []
                existing_attempt = next(
                    (
                        a
                        for a in candidates
                        if getattr(a, "status", None) == "in_progress"
                        and getattr(a, "submitted_at", None) is None
                        and getattr(a, "graded_at", None) is None
                    ),
                    None,
                )

        if existing_attempt is not None:
            attempt = existing_attempt
        else:
            attempt = await self.practice_repo.create_attempt(
                user_id=user_id,
                question_bank_id=bank_id,
                max_score=10.0,
            )

        return StartAttemptDTO(
            attempt_id=attempt.id,
            bank_id=bank.id,
            bank_name=bank.name,
            status=attempt.status,
            started_at=attempt.started_at,
            max_score=float(attempt.max_score or 10.0),
            question_count=q_count,
        )

    async def save_draft_answers(
        self,
        user_id: uuid.UUID,
        attempt_id: uuid.UUID,
        answers: list[AnswerSubmissionDTO],
    ) -> AttemptDetailDTO:
        """Persist draft student answers for an in_progress practice attempt."""
        attempt = await self.practice_repo.get_attempt(
            user_id=user_id, attempt_id=attempt_id
        )
        if attempt is None:
            raise AttemptNotFoundError(f"Practice attempt {attempt_id} not found.")

        if attempt.status != "in_progress":
            raise AttemptNotInProgressError(
                f"Không thể lưu nháp cho bài làm có trạng thái '{attempt.status}'. Chỉ cho phép khi bài làm đang 'in_progress'."
            )

        bank_questions: list[Question] = []
        raw_effective = (
            getattr(attempt.bank, "effective_questions", None)
            if getattr(attempt, "bank", None)
            else None
        )
        if isinstance(raw_effective, list) and raw_effective:
            bank_questions = raw_effective
        elif getattr(attempt, "bank", None) and getattr(attempt.bank, "questions", None):
            bank_questions = list(attempt.bank.questions)
        else:
            bank = await self.question_repo.get_bank(
                user_id=user_id, bank_id=attempt.question_bank_id
            )
            if bank:
                attempt.bank = bank
                bank_eff = getattr(bank, "effective_questions", None)
                if isinstance(bank_eff, list):
                    bank_questions = bank_eff
                elif getattr(bank, "questions", None):
                    bank_questions = list(bank.questions)

        valid_q_ids = {q.id for q in bank_questions}
        for ans in answers:
            if ans.question_id not in valid_q_ids:
                raise InvalidSubmissionError(
                    f"Question {ans.question_id} does not belong to this practice bank."
                )

        q_cnt = len(bank_questions)
        max_per_q = (
            round(float(attempt.max_score or 10.0) / q_cnt, 2) if q_cnt > 0 else 0.0
        )
        answers_payload = [
            {
                "question_id": ans.question_id,
                "answer_text": ans.answer_text or "",
                "max_score": max_per_q,
            }
            for ans in answers
        ]

        updated_attempt = await self.practice_repo.save_draft_answers(
            user_id=user_id,
            attempt_id=attempt_id,
            answers_data=answers_payload,
        )
        bank_name = updated_attempt.bank.name if getattr(updated_attempt, "bank", None) else ""
        if not bank_name or not getattr(updated_attempt.bank, "questions", None):
            bank = await self.question_repo.get_bank(
                user_id=user_id, bank_id=updated_attempt.question_bank_id
            )
            if bank:
                bank_name = bank.name
                updated_attempt.bank = bank

        return AttemptDetailDTO.from_orm_model(updated_attempt, bank_name=bank_name)

    async def get_attempt(
        self,
        user_id: uuid.UUID,
        attempt_id: uuid.UUID,
    ) -> AttemptDetailDTO:
        """Fetch attempt details strictly scoped to authenticated user.

        Args:
            user_id: Authenticated student UUID.
            attempt_id: Practice attempt UUID.

        Returns:
            AttemptDetailDTO with questions and evaluated results.

        Raises:
            AttemptNotFoundError: If attempt does not exist or user lacks ownership.
        """
        attempt = await self.practice_repo.get_attempt(
            user_id=user_id, attempt_id=attempt_id
        )
        if attempt is None:
            raise AttemptNotFoundError(f"Practice attempt {attempt_id} not found.")

        bank_name = attempt.bank.name if getattr(attempt, "bank", None) else ""
        if not bank_name or not getattr(attempt.bank, "questions", None):
            bank = await self.question_repo.get_bank(
                user_id=user_id, bank_id=attempt.question_bank_id
            )
            if bank:
                bank_name = bank.name
                attempt.bank = bank

        detail = AttemptDetailDTO.from_orm_model(attempt, bank_name=bank_name)
        if self.clo_repo is not None and detail.questions:
            unique_ids: list[uuid.UUID] = []
            seen: set[uuid.UUID] = set()
            for q in detail.questions:
                for raw in q.clo_ids:
                    try:
                        parsed = uuid.UUID(str(raw))
                    except ValueError:
                        continue
                    if parsed not in seen:
                        seen.add(parsed)
                        unique_ids.append(parsed)
            if unique_ids:
                clos = await self.clo_repo.list_by_ids(clo_ids=unique_ids, user_id=user_id)
                code_map = {str(c.id): c.code for c in clos}
                for q in detail.questions:
                    q.clo_codes = [code_map[cid] for cid in q.clo_ids if cid in code_map]
        return detail

    async def list_attempts(
        self,
        user_id: uuid.UUID,
        bank_id: uuid.UUID | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[list[AttemptDetailDTO], int]:
        """List practice attempts for student with pagination and optional bank filter.

        Args:
            user_id: Authenticated student UUID.
            bank_id: Optional question bank filter.
            skip: Pagination offset.
            limit: Maximum items per page.

        Returns:
            Tuple of (list of AttemptDetailDTO, total_count).
        """
        attempts, total_count = await self.practice_repo.list_attempts(
            user_id=user_id,
            bank_id=bank_id,
            skip=skip,
            limit=limit,
        )
        dtos = [AttemptDetailDTO.from_orm_model(a) for a in attempts]
        return dtos, total_count

    async def submit_attempt(
        self,
        user_id: uuid.UUID,
        attempt_id: uuid.UUID,
        answers: list[AnswerSubmissionDTO],
        plan_code: str = "free",
    ) -> AttemptResultDTO:
        """Submit student answers and delegate evaluation to GradingService.

        Args:
            user_id: Authenticated student UUID.
            attempt_id: Practice attempt UUID.
            answers: List of student submitted answers.
            plan_code: Subscription plan tier for AI quota check.

        Returns:
            AttemptResultDTO with final score and question-level breakdowns.

        Raises:
            AttemptNotFoundError: If attempt does not exist or user lacks ownership.
            AttemptAlreadyGradedError: If attempt has already been submitted/graded.
            InvalidSubmissionError: If submitted question IDs are not in the bank.
            QuotaExceededError: If daily AI quota is exhausted.
            QuotaServiceUnavailableError: If quota service is unreachable.
        """
        attempt = await self.practice_repo.get_attempt(
            user_id=user_id, attempt_id=attempt_id
        )
        if attempt is None:
            raise AttemptNotFoundError(f"Practice attempt {attempt_id} not found.")

        if attempt.status != "in_progress":
            raise AttemptAlreadyGradedError(
                f"Practice attempt {attempt_id} is in status '{attempt.status}' and cannot be graded again."
            )

        bank_questions: list[Question] = []
        raw_effective = getattr(attempt.bank, "effective_questions", None) if getattr(attempt, "bank", None) else None
        if isinstance(raw_effective, list) and raw_effective:
            bank_questions = raw_effective
        elif getattr(attempt, "bank", None) and getattr(attempt.bank, "questions", None):
            bank_questions = list(attempt.bank.questions)
        else:
            bank = await self.question_repo.get_bank(
                user_id=user_id, bank_id=attempt.question_bank_id
            )
            if bank:
                bank_eff = getattr(bank, "effective_questions", None)
                if isinstance(bank_eff, list):
                    bank_questions = bank_eff
                elif getattr(bank, "questions", None):
                    bank_questions = list(bank.questions)

        valid_q_ids = {q.id for q in bank_questions}
        for ans in answers:
            if ans.question_id not in valid_q_ids:
                raise InvalidSubmissionError(
                    f"Question {ans.question_id} does not belong to this practice bank."
                )

        # Best-effort record answered questions into user_question_history
        if answers and hasattr(self.question_repo, "record_user_question_history"):
            try:
                await self.question_repo.record_user_question_history(
                    user_id=user_id,
                    question_ids=[ans.question_id for ans in answers],
                )
            except Exception as exc:
                logger.warning("Failed to record user_question_history: %s", exc)

        if type(self.grading_service) is GradingService:
            return await self.grading_service.grade_attempt(
                user_id=user_id,
                attempt_id=attempt_id,
                answers=answers,
                plan_code=plan_code,
                preloaded_attempt=attempt,
                force_sync=False,
            )

        return await self.grading_service.grade_attempt(
            user_id=user_id,
            attempt_id=attempt_id,
            answers=answers,
            plan_code=plan_code,
            force_sync=False,
        )

    async def regrade_attempt(
        self,
        user_id: uuid.UUID,
        attempt_id: uuid.UUID,
        plan_code: str = "free",
    ) -> AttemptResultDTO:
        """Trigger re-evaluation of a practice attempt that failed or was stuck."""
        return await self.grading_service.regrade_attempt(
            user_id=user_id,
            attempt_id=attempt_id,
            plan_code=plan_code,
        )

    async def get_bank_statistics(
        self,
        user_id: uuid.UUID,
        bank_id: uuid.UUID,
    ) -> BankStatisticsDTO:
        """Compute aggregate performance metrics across student's attempts for a bank.

        Args:
            user_id: Authenticated student UUID.
            bank_id: Target question bank UUID.

        Returns:
            BankStatisticsDTO with attempts count, completed count, average and highest scores.

        Raises:
            QuestionBankNotFoundError: If question bank does not exist or user lacks ownership.
        """
        if isinstance(self.question_repo, QuestionRepository):
            exists = await self.question_repo.bank_exists(user_id=user_id, bank_id=bank_id)
        else:
            exists = (await self.question_repo.get_bank(user_id=user_id, bank_id=bank_id)) is not None
        if not exists:
            raise QuestionBankNotFoundError(f"Question bank {bank_id} not found.")

        if isinstance(self.practice_repo, PracticeRepository):
            stats = await self.practice_repo.get_bank_attempt_stats(
                user_id=user_id, bank_id=bank_id
            )
            return BankStatisticsDTO(
                bank_id=bank_id,
                total_attempts=int(stats["total_attempts"]),
                completed_attempts=int(stats["completed_attempts"]),
                average_score=float(stats["average_score"]),
                highest_score=float(stats["highest_score"]),
                max_possible_score=float(stats["max_possible_score"]),
            )

        attempts, total_count = await self.practice_repo.list_attempts(
            user_id=user_id,
            bank_id=bank_id,
            skip=0,
            limit=1000,
        )

        completed_attempts = [
            a
            for a in attempts
            if a.status in ("graded", "submitted") and a.total_score is not None
        ]
        completed_count = len(completed_attempts)

        if completed_count > 0:
            scores = [
                float(a.total_score)
                for a in completed_attempts
                if a.total_score is not None
            ]
            avg_score = round(sum(scores) / completed_count, 2)
            high_score = round(max(scores), 2)
            max_scores = [float(a.max_score or 10.0) for a in completed_attempts]
            max_possible = round(max(max_scores), 2)
        else:
            avg_score = 0.0
            high_score = 0.0
            max_possible = (
                10.0
                if not attempts
                else round(float(attempts[0].max_score or 10.0), 2)
            )

        return BankStatisticsDTO(
            bank_id=bank_id,
            total_attempts=total_count,
            completed_attempts=completed_count,
            average_score=avg_score,
            highest_score=high_score,
            max_possible_score=max_possible,
        )

    async def upload_attempt_file(
        self,
        user_id: uuid.UUID,
        attempt_id: uuid.UUID,
        question_id: uuid.UUID,
        file_name: str,
        file_bytes: bytes,
        raw_content_type: str | None = None,
    ) -> AttemptFileDTO:
        """Upload and attach a file to a question within an in_progress practice attempt.

        Enforces:
        - Strict tenant isolation and ownership.
        - Attempt must be in 'in_progress' status.
        - Question must belong to the question bank.
        - Max 20 MB per file, max 3 files per question.
        - Magic bytes and extension validation.
        """
        attempt = await self.practice_repo.get_attempt(
            user_id=user_id, attempt_id=attempt_id
        )
        if attempt is None:
            raise AttemptNotFoundError(f"Practice attempt {attempt_id} not found.")

        if attempt.status != "in_progress":
            raise AttemptNotInProgressError(
                f"Không thể đính kèm tệp vào bài làm có trạng thái '{attempt.status}'. Chỉ cho phép khi bài làm đang 'in_progress'."
            )

        # Validate that question belongs to the attempt's bank
        bank_questions: list[Question] = []
        raw_effective = getattr(attempt.bank, "effective_questions", None) if getattr(attempt, "bank", None) else None
        if isinstance(raw_effective, list) and raw_effective:
            bank_questions = raw_effective
        elif getattr(attempt, "bank", None) and getattr(attempt.bank, "questions", None):
            bank_questions = list(attempt.bank.questions)
        else:
            bank = await self.question_repo.get_bank(
                user_id=user_id, bank_id=attempt.question_bank_id
            )
            if bank:
                bank_eff = getattr(bank, "effective_questions", None)
                if isinstance(bank_eff, list):
                    bank_questions = bank_eff
                elif getattr(bank, "questions", None):
                    bank_questions = list(bank.questions)

        if question_id not in {q.id for q in bank_questions}:
            raise InvalidSubmissionError(
                f"Câu hỏi {question_id} không thuộc bộ đề của bài luyện tập này."
            )

        # Enforce file count limit per question (max 3 files)
        current_file_count = await self.practice_repo.count_question_files(
            attempt_id=attempt_id, question_id=question_id
        )
        if current_file_count >= MAX_FILES_PER_QUESTION:
            raise FileLimitExceededError(
                f"Mỗi câu hỏi chỉ được phép đính kèm tối đa {MAX_FILES_PER_QUESTION} tệp tin."
            )

        # Validate file size, extension, and authentic magic bytes
        canonical_mime = validate_attempt_file_payload(
            filename=file_name,
            file_bytes=file_bytes,
            raw_content_type=raw_content_type,
        )

        # Store object in MinIO under partitioned key hierarchy
        file_uuid = uuid.uuid4()
        minio_key = f"practice_attempts/{attempt_id}/{question_id}/{file_uuid}_{file_name}"
        self.storage_client.upload_file(
            object_name=minio_key,
            file_data=file_bytes,
            length=len(file_bytes),
            content_type=canonical_mime,
        )

        attempt_file = await self.practice_repo.add_attempt_file(
            attempt_id=attempt_id,
            question_id=question_id,
            user_id=user_id,
            minio_key=minio_key,
            file_name=file_name,
            file_type=canonical_mime,
            file_size_bytes=len(file_bytes),
        )

        return AttemptFileDTO(
            id=attempt_file.id,
            attempt_id=attempt_file.attempt_id,
            question_id=attempt_file.question_id,
            user_id=attempt_file.user_id,
            file_name=attempt_file.file_name,
            file_type=attempt_file.file_type,
            file_size_bytes=attempt_file.file_size_bytes,
            created_at=attempt_file.created_at,
            download_url=f"/api/v1/practice/attempts/{attempt_id}/files/{attempt_file.id}/download",
        )

    async def delete_attempt_file(
        self,
        user_id: uuid.UUID,
        attempt_id: uuid.UUID,
        file_id: uuid.UUID,
    ) -> None:
        """Delete an uploaded attempt file and clean up MinIO storage.

        Only allowed while attempt is 'in_progress'.
        """
        attempt = await self.practice_repo.get_attempt(
            user_id=user_id, attempt_id=attempt_id
        )
        if attempt is None:
            raise AttemptNotFoundError(f"Practice attempt {attempt_id} not found.")

        if attempt.status != "in_progress":
            raise AttemptNotInProgressError(
                f"Không thể xóa tệp khỏi bài làm có trạng thái '{attempt.status}'. Chỉ cho phép khi bài làm đang 'in_progress'."
            )

        attempt_file = await self.practice_repo.get_attempt_file(
            file_id=file_id, user_id=user_id
        )
        if attempt_file is None or attempt_file.attempt_id != attempt_id:
            raise AttemptFileNotFoundError(
                f"Tệp đính kèm {file_id} không tồn tại hoặc không thuộc bài làm này."
            )

        minio_key = attempt_file.minio_key
        await self.practice_repo.delete_attempt_file(file_id=file_id, user_id=user_id)

        try:
            self.storage_client.delete_file(minio_key)
        except Exception as exc:
            logger.warning("Failed to delete MinIO object %s: %s", minio_key, exc)

    async def get_attempt_file_download(
        self,
        user_id: uuid.UUID,
        attempt_id: uuid.UUID,
        file_id: uuid.UUID,
    ) -> tuple[bytes, str, str]:
        """Fetch attempt file bytes for download with strict ownership verification."""
        attempt = await self.practice_repo.get_attempt(
            user_id=user_id, attempt_id=attempt_id
        )
        if attempt is None:
            raise AttemptNotFoundError(f"Practice attempt {attempt_id} not found.")

        attempt_file = await self.practice_repo.get_attempt_file(
            file_id=file_id, user_id=user_id
        )
        if attempt_file is None or attempt_file.attempt_id != attempt_id:
            raise AttemptFileNotFoundError(
                f"Tệp đính kèm {file_id} không tồn tại hoặc không thuộc bài làm này."
            )

        data = self.storage_client.download_file(attempt_file.minio_key)
        return data, attempt_file.file_name, attempt_file.file_type

    async def delete_attempt(
        self,
        user_id: uuid.UUID,
        attempt_id: uuid.UUID,
    ) -> None:
        """Delete a practice attempt, associated files from DB, and clean up MinIO storage objects."""
        attempt = await self.practice_repo.get_attempt(
            user_id=user_id, attempt_id=attempt_id
        )
        if attempt is None:
            raise AttemptNotFoundError(f"Practice attempt {attempt_id} not found.")

        files = await self.practice_repo.delete_all_attempt_files(attempt_id=attempt_id)
        for f in files:
            try:
                self.storage_client.delete_file(f.minio_key)
            except Exception as exc:
                logger.warning("Failed to clean up MinIO file %s: %s", f.minio_key, exc)

        await self.practice_repo.delete_attempt(user_id=user_id, attempt_id=attempt_id)


# ---------------------------------------------------------------------------
# Dependency Provider
# ---------------------------------------------------------------------------


async def get_practice_service(
    practice_repo: Annotated[PracticeRepository, Depends(get_practice_repo)],
    question_repo: Annotated[QuestionRepository, Depends(get_question_repo)],
    grading_service: Annotated[GradingService, Depends(get_grading_service)],
    storage_client: Annotated[MinIOStorageClient, Depends(get_storage_client)],
    clo_repo: Annotated[CLORepository, Depends(get_clo_repo)],
) -> PracticeService:
    """FastAPI dependency yielding a PracticeService instance."""
    primary_has_db = getattr(practice_repo, "session", None) is not None
    resolved_clo_repo = (
        None
        if (
            type(clo_repo) is CLORepository
            and getattr(clo_repo, "session", None) is not None
            and not primary_has_db
        )
        else clo_repo
    )
    return PracticeService(
        practice_repo=practice_repo,
        question_repo=question_repo,
        grading_service=grading_service,
        storage_client=storage_client,
        clo_repo=resolved_clo_repo,
    )

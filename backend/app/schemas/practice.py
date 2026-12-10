"""Pydantic request and response schemas for practice API."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.question_banks import PracticeQuestionDTO


class RubricCriterionGrade(BaseModel):
    """Itemized evaluation grade and comment for a specific rubric criterion."""

    criterion_name: str = Field(
        ...,
        description="Name of the rubric criterion (e.g. Content Accuracy, Completeness, Structure).",
    )
    max_points: float = Field(
        ...,
        description="Maximum possible points for this criterion.",
    )
    awarded_points: float = Field(
        ...,
        description="Points awarded for this criterion (must be between 0 and max_points).",
    )
    comment: str = Field(
        ...,
        description="Evaluation feedback and suggestions for improvement.",
    )


class AttemptFileDTO(BaseModel):
    """DTO representing an uploaded attempt file (NR-04)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    attempt_id: uuid.UUID
    question_id: uuid.UUID
    user_id: uuid.UUID
    file_name: str
    file_type: str
    file_size_bytes: int
    created_at: datetime
    download_url: str | None = None


class AnswerSubmissionDTO(BaseModel):
    """DTO representing a single student answer submitted for grading."""

    model_config = ConfigDict(from_attributes=True)

    question_id: uuid.UUID
    answer_text: str = ""


class AnswerResultDTO(BaseModel):
    """DTO representing an evaluated answer result for a single question."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    attempt_id: uuid.UUID
    question_id: uuid.UUID
    question_type: str | None = None
    question_content: str | None = None
    answer_text: str | None = None
    score: float | None = None
    max_score: float | None = None
    feedback: str | None = None
    rationale: str | None = None
    rubric_breakdown: list[dict[str, Any]] | list[RubricCriterionGrade] | None = None
    reference_answer: str | None = None
    grader_model: str | None = None
    confidence_score: float | None = None
    confidence_level: str | None = None
    confidence_breakdown: dict[str, Any] | None = None
    grading_tier: str | None = None
    semantic_similarity: float | None = None
    needs_review: bool = False
    cited_chunk_ids: list[str] | None = None
    graded_at: datetime | None = None
    files: list[AttemptFileDTO] = Field(default_factory=list)

    @classmethod
    def from_orm_model(
        cls,
        obj: Any,
        files: list[AttemptFileDTO] | None = None,
    ) -> AnswerResultDTO:
        """Create DTO from PracticeAnswerResult ORM entity."""
        q_type = obj.question.question_type if obj.question else None
        q_content = obj.question.content if obj.question else None
        raw_conf = getattr(obj, "confidence_score", None)
        raw_sim = getattr(obj, "semantic_similarity", None)
        return cls(
            id=obj.id,
            attempt_id=obj.attempt_id,
            question_id=obj.question_id,
            question_type=q_type,
            question_content=q_content,
            answer_text=obj.answer_text,
            score=float(obj.score) if obj.score is not None else None,
            max_score=float(obj.max_score) if obj.max_score is not None else None,
            feedback=obj.feedback,
            rationale=obj.rationale,
            rubric_breakdown=obj.rubric_breakdown,
            reference_answer=obj.reference_answer,
            grader_model=obj.grader_model,
            confidence_score=float(raw_conf) if raw_conf is not None else None,
            confidence_level=getattr(obj, "confidence_level", None),
            confidence_breakdown=getattr(obj, "confidence_breakdown", None),
            grading_tier=getattr(obj, "grading_tier", None),
            semantic_similarity=float(raw_sim) if raw_sim is not None else None,
            needs_review=bool(getattr(obj, "needs_review", False)),
            cited_chunk_ids=getattr(obj, "cited_chunk_ids", None),
            graded_at=obj.graded_at,
            files=files or [],
        )


PracticeAttemptStatus = Literal[
    "in_progress",
    "submitted",
    "grading",
    "graded",
    "failed",
    "grading_failed",
    "pending_regrade",
]


class AttemptResultDTO(BaseModel):
    """DTO representing the overall practice attempt status and scores."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    question_bank_id: uuid.UUID
    status: PracticeAttemptStatus
    total_score: float | None = None
    max_score: float | None = None
    percentage: float | None = None
    started_at: datetime
    submitted_at: datetime | None = None
    graded_at: datetime | None = None
    results: list[AnswerResultDTO] = Field(default_factory=list)

    @classmethod
    def from_orm_model(cls, obj: Any) -> AttemptResultDTO:
        """Create DTO from PracticeAttempt ORM entity."""
        tot = float(obj.total_score) if obj.total_score is not None else None
        mx = float(obj.max_score) if obj.max_score is not None else None
        pct = (
            round((tot / mx) * 100, 2)
            if tot is not None and mx is not None and mx > 0
            else None
        )
        raw_files = getattr(obj, "files", None) or []
        files_by_q: dict[uuid.UUID, list[AttemptFileDTO]] = {}
        for f in raw_files:
            dto = AttemptFileDTO(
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
            files_by_q.setdefault(f.question_id, []).append(dto)

        return cls(
            id=obj.id,
            user_id=obj.user_id,
            question_bank_id=obj.question_bank_id,
            status=cast(PracticeAttemptStatus, obj.status),
            total_score=tot,
            max_score=mx,
            percentage=pct,
            started_at=obj.started_at,
            submitted_at=obj.submitted_at,
            graded_at=obj.graded_at,
            results=[
                AnswerResultDTO.from_orm_model(r, files=files_by_q.get(r.question_id, []))
                for r in (obj.results or [])
            ],
        )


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
    submitted_at: datetime | None = None
    graded_at: datetime | None = None
    questions: list[PracticeQuestionDTO] = Field(default_factory=list)
    results: list[AnswerResultDTO] = Field(default_factory=list)
    files: list[AttemptFileDTO] = Field(default_factory=list)

    @classmethod
    def from_orm_model(
        cls, obj: Any, bank_name: str | None = None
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
        if raw_results:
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


class StartAttemptResponse(BaseModel):
    """Standard envelope for starting a practice attempt."""

    success: bool = True
    data: StartAttemptDTO
    message: str = "Practice attempt started successfully."


class AttemptListResponse(BaseModel):
    """Standard envelope for listing practice attempts."""

    success: bool = True
    data: list[AttemptDetailDTO]
    message: str = "Practice attempts retrieved successfully."
    meta: dict[str, Any] | None = None


class AttemptDetailResponse(BaseModel):
    """Standard envelope for fetching a single practice attempt detail."""

    success: bool = True
    data: AttemptDetailDTO
    message: str = "Practice attempt retrieved successfully."


class SubmitAttemptRequest(BaseModel):
    """Request payload for submitting answers to a practice attempt."""

    answers: list[AnswerSubmissionDTO] = Field(
        default_factory=list,
        description="List of student answers submitted for evaluation",
    )


class SubmitAttemptResponse(BaseModel):
    """Standard envelope for submitting and grading a practice attempt."""

    success: bool = True
    data: AttemptResultDTO
    message: str = "Practice attempt submitted and graded successfully."


class BankStatisticsResponse(BaseModel):
    """Standard envelope for question bank practice statistics."""

    success: bool = True
    data: BankStatisticsDTO
    message: str = "Bank practice statistics retrieved successfully."


class AttemptFileUploadResponse(BaseModel):
    """Standard envelope for uploading an attempt file (NR-04)."""

    success: bool = True
    data: AttemptFileDTO
    message: str = "Tệp đính kèm bài làm đã được tải lên thành công."


class AttemptFileDeleteResponse(BaseModel):
    """Standard envelope for deleting an attempt file (NR-04)."""

    success: bool = True
    message: str = "Tệp đính kèm bài làm đã được xóa thành công."


__all__ = [
    "StartAttemptResponse",
    "AttemptListResponse",
    "AttemptDetailResponse",
    "SubmitAttemptRequest",
    "SubmitAttemptResponse",
    "BankStatisticsResponse",
    "AttemptFileUploadResponse",
    "AttemptFileDeleteResponse",
]

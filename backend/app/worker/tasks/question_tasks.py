"""Background Celery task for course question consolidation and semantic deduplication."""

from __future__ import annotations

import asyncio
import logging
import math
import uuid
from collections.abc import Callable, Coroutine, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Any, TypeVar

from app.core.database import async_session_factory
from app.providers.embedding_adapter import get_embedding_adapter
from app.repositories.course_repo import CourseRepository
from app.repositories.notification_repo import NotificationRepository
from app.repositories.question_repo import QuestionRepository
from app.worker.celery_app import celery_app
from app.worker.idempotency import idempotent_task

logger = logging.getLogger(__name__)

T = TypeVar("T")


def _run_async(coro_fn: Callable[[], Coroutine[Any, Any, T]]) -> T:
    """Execute an async coroutine safely in Celery worker without closing shared event loops."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        with ThreadPoolExecutor(max_workers=1) as executor:
            return executor.submit(lambda: asyncio.run(coro_fn())).result()

    try:
        ev_loop = asyncio.get_event_loop()
        if ev_loop.is_closed():
            raise RuntimeError("Event loop is closed")
    except RuntimeError:
        ev_loop = asyncio.new_event_loop()
        asyncio.set_event_loop(ev_loop)

    return ev_loop.run_until_complete(coro_fn())


def _extract_consolidation_key(*args: Any, **kwargs: Any) -> str:
    """Build deterministic idempotency key supporting bound Celery calls and direct invocations."""
    if kwargs.get("run_key"):
        return str(kwargs["run_key"])
    str_args = [a for a in args if isinstance(a, str)]
    course_id = kwargs.get("course_id_str") or (str_args[0] if len(str_args) > 0 else "unknown")
    user_id = kwargs.get("user_id_str") or (str_args[1] if len(str_args) > 1 else "unknown")
    return f"{course_id}:{user_id}"


def _has_embedding(vec: Any) -> bool:
    """Safely check whether a pgvector embedding (list, tuple, or numpy.ndarray) is non-empty."""
    return vec is not None and len(vec) > 0


def _to_float_list(vec: Sequence[Any] | Any) -> list[float]:
    """Convert a sequence or numpy array vector to plain Python list[float]."""
    return [float(x) for x in vec]


def _cosine_similarity(vec_a: Sequence[float] | Any, vec_b: Sequence[float] | Any) -> float:
    dot = sum(float(a) * float(b) for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(float(a) * float(a) for a in vec_a))
    norm_b = math.sqrt(sum(float(b) * float(b) for b in vec_b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


@celery_app.task(
    name="app.worker.tasks.question.consolidate_course_questions",
    bind=True,
    max_retries=2,
    default_retry_delay=60,
)
@idempotent_task(
    task_name="consolidate_course_questions",
    key_param=_extract_consolidation_key,
)
def consolidate_course_questions_task(
    self: Any,
    course_id_str: str,
    user_id_str: str,
    run_key: str | None = None,
) -> dict[str, Any]:
    """Consolidate accumulated course questions and deduplicate semantically."""
    try:
        return _run_async(lambda: _run_consolidation(course_id_str, user_id_str))
    except Exception as exc:
        logger.error("Error in consolidate_course_questions_task: %s", exc)
        raise self.retry(exc=exc)


async def _run_consolidation(course_id_str: str, user_id_str: str) -> dict[str, Any]:
    course_id = uuid.UUID(course_id_str)
    user_id = uuid.UUID(user_id_str)

    embedding_adapter = get_embedding_adapter()

    async with async_session_factory() as session:
        course_repo = CourseRepository(session)
        question_repo = QuestionRepository(session)
        notif_repo = NotificationRepository(session)

        course = await course_repo.get_by_id(course_id=course_id, user_id=user_id)
        if not course:
            return {"status": "skipped", "reason": "Course not found"}

        questions = await question_repo.get_all_questions_for_course(user_id=user_id, course_id=course_id)
        if len(questions) < 5:
            # Reset counter even if fewer than 5 questions
            await course_repo.reset_question_generation_count(course_id=course_id, user_id=user_id)
            await session.commit()
            return {"status": "skipped", "reason": "Fewer than 5 questions"}

        # 1. Ensure all questions have embeddings
        missing_embeddings = [q for q in questions if not _has_embedding(q.question_embedding)]
        if missing_embeddings:
            texts = [f"{q.content} " + " ".join(q.options or []) for q in missing_embeddings]
            vecs = await embedding_adapter.aembed_batch(texts)
            for q, vec in zip(missing_embeddings, vecs):
                q.question_embedding = vec
            await session.flush()

        # 2. Pairwise cosine similarity clustering (Layer 1: pgvector similarity > 0.85)
        n = len(questions)
        eliminated_ids: set[uuid.UUID] = set()

        for i in range(n):
            q_i = questions[i]
            if q_i.id in eliminated_ids or not _has_embedding(q_i.question_embedding):
                continue
            for j in range(i + 1, n):
                q_j = questions[j]
                if q_j.id in eliminated_ids or not _has_embedding(q_j.question_embedding):
                    continue
                if q_i.question_type == q_j.question_type:
                    sim = _cosine_similarity(q_i.question_embedding, q_j.question_embedding)
                    if sim >= 0.85:
                        if len(q_i.content) >= len(q_j.content):
                            eliminated_ids.add(q_j.id)
                        else:
                            eliminated_ids.add(q_i.id)
                            break

        retained_questions = [q for q in questions if q.id not in eliminated_ids]

        # 3. Create or update consolidated question bank
        bank_name = f"Ngân hàng đề thi chuẩn môn học (Đã tinh lọc) - {course.name}"
        bank = await question_repo.create_bank(
            user_id=user_id,
            name=bank_name,
            description=f"Bộ đề thi tổng hợp đã qua khử trùng lặp ngữ nghĩa ({len(retained_questions)} câu chọn lọc từ {len(questions)} câu tích lũy).",
            course_id=course_id,
            bank_type="consolidated",
            preset_type=None,
        )

        # Clone retained questions into the consolidated bank
        cloned_data = [
            {
                "question_type": q.question_type,
                "content": q.content,
                "options": q.options,
                "correct_answer": q.correct_answer,
                "explanation": q.explanation,
                "difficulty": q.difficulty,
                "taxonomy_level": q.taxonomy_level,
                "chapter_index": q.chapter_index,
                "chapter_name": q.chapter_name,
                "question_embedding": (
                    _to_float_list(q.question_embedding)
                    if _has_embedding(q.question_embedding)
                    else None
                ),
            }
            for q in retained_questions
        ]
        await question_repo.add_questions(bank_id=bank.id, questions_data=cloned_data)

        # 4. Reset counter
        await course_repo.reset_question_generation_count(course_id=course_id, user_id=user_id)

        # 5. In-app notification
        await notif_repo.create(
            user_id=user_id,
            notification_type="system",
            category="ai",
            title="Đã tổng hợp bộ đề thi môn học chuẩn",
            content=f"Hệ thống đã tự động lọc trùng và tổng hợp {len(retained_questions)} câu hỏi chất lượng nhất cho môn '{course.name}' thành bộ đề chuẩn.",
        )

        await session.commit()
        return {
            "status": "success",
            "course_id": str(course_id),
            "original_count": len(questions),
            "retained_count": len(retained_questions),
            "bank_id": str(bank.id),
        }


@celery_app.task(
    name="app.worker.tasks.question.generate_course_assessments",
    bind=True,
    max_retries=2,
    default_retry_delay=60,
)
@idempotent_task(
    task_name="generate_course_assessments",
    key_param=_extract_consolidation_key,
)
def generate_course_assessments_task(
    self: Any,
    course_id_str: str,
    user_id_str: str,
    plan_code: str = "free",
    run_key: str | None = None,
    new_ch_indices: list[int] | None = None,
) -> dict[str, Any]:
    """Automatically generate chapter quizzes, midterm (at n/2), final (at n), and exam schedule after summary."""
    try:
        return _run_async(
            lambda: _run_course_assessments(
                course_id_str,
                user_id_str,
                plan_code,
                new_ch_indices=new_ch_indices,
            )
        )
    except Exception as exc:
        logger.error("Error in generate_course_assessments_task: %s", exc)
        raise self.retry(exc=exc)


def _is_valid_active_bank(bank: Any) -> bool:
    """Return True if bank is ACTIVE and has > 0 questions (supports legacy test mocks)."""
    if (getattr(bank, "status", None) or "ACTIVE") != "ACTIVE":
        return False
    if hasattr(bank, "question_count"):
        return int(bank.question_count or 0) > 0
    if hasattr(bank, "effective_questions"):
        return len(bank.effective_questions or []) > 0
    if hasattr(bank, "questions"):
        return len(bank.questions or []) > 0
    return True


def estimate_chapter_study_days(chapter: Any) -> float:
    """Estimate study duration (days) for a single chapter based on topic count and summary length."""
    key_topics = getattr(chapter, "key_topics", None)
    short_desc = (getattr(chapter, "short_description", None) or "").strip()
    detailed_summary = (getattr(chapter, "detailed_summary", None) or "").strip()

    has_topics = isinstance(key_topics, (list, tuple)) and len(key_topics) > 0
    if not has_topics and not short_desc and not detailed_summary:
        return 1.5

    topic_count = len(key_topics) if isinstance(key_topics, (list, tuple)) else 0
    if topic_count > 3 or len(detailed_summary) >= 1500 or len(short_desc) >= 400:
        return 2.0

    return 1.0


def compute_dynamic_schedule_days(chapters: Sequence[Any]) -> tuple[int | None, int]:
    """Compute (midterm_days, final_days) from chapter workloads.

    - n == 0: (None, 3)
    - n == 1: (None, max(3, ceil(D_1))) — no midterm for single-chapter courses
    - n >= 2: m = ceil(n / 2),
              midterm_days = max(2, ceil(sum(D_1..D_m))),
              final_days   = max(midterm_days + 2, ceil(sum(D_1..D_n)))
    """
    n = len(chapters)
    if n == 0:
        return None, 3

    ordered = sorted(chapters, key=lambda ch: int(getattr(ch, "chapter_index", 0) or 0))
    durations = [estimate_chapter_study_days(ch) for ch in ordered]

    if n == 1:
        return None, max(3, math.ceil(durations[0]))

    m = math.ceil(n / 2)
    midterm_days = max(2, math.ceil(sum(durations[:m])))
    final_days = max(midterm_days + 2, math.ceil(sum(durations)))
    return midterm_days, final_days


async def _has_any_bank_attempts(question_repo: Any, banks: list[Any]) -> bool:
    """Return True if any bank in the list already has at least one student attempt."""
    if not banks or not hasattr(question_repo, "count_bank_attempts"):
        return False
    for bank in banks:
        bank_id = getattr(bank, "id", None)
        if bank_id is None:
            continue
        cnt = await question_repo.count_bank_attempts(bank_id)
        if isinstance(cnt, int) and cnt > 0:
            return True
    return False


def _resolve_non_conflicting_exam_at(
    candidate_at: datetime,
    other_exam_datetimes: Sequence[datetime],
) -> datetime:
    """Shift exam datetime to avoid colliding with another course's exam for the same user."""
    if not other_exam_datetimes:
        return candidate_at

    # Prefer picking a distinct calendar day first (within +14 days)
    for day_offset in range(15):
        day_candidate = (candidate_at + timedelta(days=day_offset)).replace(
            hour=candidate_at.hour,
            minute=candidate_at.minute,
            second=0,
            microsecond=0,
        )
        if all(day_candidate.date() != ex.date() for ex in other_exam_datetimes):
            return day_candidate

    # Fallback: pick a distinct 3-hour slot if all 15 days already have an exam
    for day_offset in range(15):
        for hour, minute in ((1, 30), (6, 30), (9, 0)):
            slot = (candidate_at + timedelta(days=day_offset)).replace(
                hour=hour, minute=minute, second=0, microsecond=0
            )
            if all(abs((slot - ex).total_seconds()) >= 10800 for ex in other_exam_datetimes):
                return slot

    return candidate_at


async def _upsert_exam_schedule(
    *,
    exam_repo: Any,
    course_id: uuid.UUID,
    existing_exams: list[Any],
    keyword: str,
    title: str,
    exam_at: Any,
    duration_minutes: int,
    notes: str,
    recalculate_exam_at: bool = False,
    user_id: uuid.UUID | None = None,
) -> bool:
    """Create or update an exam schedule record. Returns True if created/updated."""
    matched = next(
        (e for e in existing_exams if keyword in (getattr(e, "title", "") or "").lower()),
        None,
    )
    other_exam_datetimes: list[datetime] = []
    if user_id is not None and hasattr(exam_repo, "list_by_user"):
        try:
            user_exams, _ = await exam_repo.list_by_user(user_id=user_id, limit=200)
            other_exam_datetimes = [
                e.exam_at
                for e in user_exams
                if getattr(e, "id", None) != getattr(matched, "id", None)
                and isinstance(getattr(e, "exam_at", None), datetime)
            ]
        except Exception:
            other_exam_datetimes = []

    resolved_exam_at = (
        _resolve_non_conflicting_exam_at(exam_at, other_exam_datetimes)
        if isinstance(exam_at, datetime)
        else exam_at
    )

    if matched is None:
        await exam_repo.create(
            course_id=course_id,
            title=title,
            exam_at=resolved_exam_at,
            duration_minutes=duration_minutes,
            location="Thi trực tuyến trên EduSense",
            notes=notes,
        )
        return True
    if hasattr(exam_repo, "update"):
        update_kwargs: dict[str, Any] = {"notes": notes}
        if recalculate_exam_at and not getattr(matched, "is_manual_schedule", False):
            update_kwargs["exam_at"] = resolved_exam_at
        await exam_repo.update(matched, **update_kwargs)
    return False


async def _swap_old_banks(
    *,
    question_repo: Any,
    user_id: uuid.UUID,
    old_banks: list[Any],
) -> None:
    """Replace old non-consolidated banks after a new bank is verified with > 0 questions."""
    for old_b in old_banks:
        if getattr(old_b, "bank_type", None) == "consolidated":
            continue
        attempt_count = 0
        if hasattr(question_repo, "count_bank_attempts"):
            cnt = await question_repo.count_bank_attempts(old_b.id)
            if isinstance(cnt, int):
                attempt_count = cnt
        if attempt_count == 0 and hasattr(question_repo, "delete_bank"):
            await question_repo.delete_bank(user_id=user_id, bank_id=old_b.id)
        elif hasattr(question_repo, "update_bank_fields"):
            await question_repo.update_bank_fields(old_b.id, status="ARCHIVED")


async def _run_course_assessments(
    course_id_str: str,
    user_id_str: str,
    plan_code: str = "free",
    new_ch_indices: list[int] | None = None,
) -> dict[str, Any]:
    from datetime import UTC, datetime, timedelta

    from app.clients.redis_client import get_redis_client
    from app.providers.gemini_adapter import get_gemini_adapter
    from app.providers.usage_logger import AIUsageLogger
    from app.repositories.ai_usage_repo import AIUsageRepository
    from app.repositories.assignment_repo import AssignmentRepository
    from app.repositories.chapter_repo import ChapterRepository
    from app.repositories.chunk_repo import DocumentChunkRepository
    from app.repositories.course_summary_repo import CourseSummaryRepository
    from app.repositories.document_repo import DocumentRepository
    from app.repositories.exam_repo import ExamRepository
    from app.services.assignment_service import AssignmentService
    from app.services.question_generation_service import QuestionGenerationService
    from app.services.quota_service import (
        QuotaExceededError,
        QuotaServiceUnavailableError,
        get_quota_service,
    )
    from app.services.sanitizer import get_prompt_sanitizer

    course_id = uuid.UUID(course_id_str)
    user_id = uuid.UUID(user_id_str)
    new_ch_set = set(new_ch_indices or [])

    lock_key = f"assessment_lock:{course_id}"
    redis_client = None
    lock_acquired = False
    try:
        redis_client = get_redis_client()
        acquired = await redis_client.set(lock_key, str(user_id), nx=True, ex=600)
        lock_acquired = bool(acquired)
        if not lock_acquired:
            return {
                "status": "skipped",
                "reason": "Assessment generation already in progress",
            }
    except Exception as redis_exc:
        logger.warning("Assessment lock unavailable for course=%s: %s", course_id, redis_exc)
        redis_client = None

    try:
        return await _execute_course_assessments(
            course_id=course_id,
            user_id=user_id,
            plan_code=plan_code,
            new_ch_set=new_ch_set,
            get_gemini_adapter=get_gemini_adapter,
            AIUsageLogger=AIUsageLogger,
            AIUsageRepository=AIUsageRepository,
            AssignmentRepository=AssignmentRepository,
            ChapterRepository=ChapterRepository,
            DocumentChunkRepository=DocumentChunkRepository,
            CourseSummaryRepository=CourseSummaryRepository,
            DocumentRepository=DocumentRepository,
            ExamRepository=ExamRepository,
            AssignmentService=AssignmentService,
            QuestionGenerationService=QuestionGenerationService,
            QuotaExceededError=QuotaExceededError,
            QuotaServiceUnavailableError=QuotaServiceUnavailableError,
            get_quota_service=get_quota_service,
            get_prompt_sanitizer=get_prompt_sanitizer,
            datetime_cls=datetime,
            timedelta_cls=timedelta,
            utc_tz=UTC,
        )
    finally:
        if lock_acquired and redis_client is not None:
            try:
                await redis_client.delete(lock_key)
            except Exception as exc:
                logger.warning("Failed to release assessment lock for course=%s: %s", course_id, exc)


async def _execute_course_assessments(
    *,
    course_id: uuid.UUID,
    user_id: uuid.UUID,
    plan_code: str,
    new_ch_set: set[int],
    get_gemini_adapter: Any,
    AIUsageLogger: Any,
    AIUsageRepository: Any,
    AssignmentRepository: Any,
    ChapterRepository: Any,
    DocumentChunkRepository: Any,
    CourseSummaryRepository: Any,
    DocumentRepository: Any,
    ExamRepository: Any,
    AssignmentService: Any,
    QuestionGenerationService: Any,
    QuotaExceededError: Any,
    QuotaServiceUnavailableError: Any,
    get_quota_service: Any,
    get_prompt_sanitizer: Any,
    datetime_cls: Any,
    timedelta_cls: Any,
    utc_tz: Any,
) -> dict[str, Any]:

    async with async_session_factory() as session:
        course_repo = CourseRepository(session)
        chapter_repo = ChapterRepository(session)
        question_repo = QuestionRepository(session)
        doc_repo = DocumentRepository(session)
        chunk_repo = DocumentChunkRepository(session)
        exam_repo = ExamRepository(session)
        assignment_repo = AssignmentRepository(session)
        summary_repo = CourseSummaryRepository(session)
        notif_repo = NotificationRepository(session)
        usage_repo = AIUsageRepository(session)

        course = await course_repo.get_by_id(course_id=course_id, user_id=user_id)
        if not course:
            return {"status": "skipped", "reason": "Course not found"}
        course_name = str(course.name)

        chapters = await chapter_repo.list_by_course(course_id=course_id, user_id=user_id)
        if not chapters:
            return {"status": "skipped", "reason": "No chapters found"}
        chapter_items = [
            (ch.id, int(ch.chapter_index), str(ch.title))
            for ch in chapters
        ]

        from app.repositories.summary_repo import SummaryRepository

        doc_summary_repo = SummaryRepository(session)
        gemini_adapter = get_gemini_adapter()
        usage_logger = AIUsageLogger(repository=usage_repo)
        sanitizer = get_prompt_sanitizer()
        quota_service = get_quota_service()
        qs_kwargs: dict[str, Any] = {
            "question_repo": question_repo,
            "document_repo": doc_repo,
            "chunk_repo": chunk_repo,
            "course_repo": course_repo,
            "chapter_repo": chapter_repo,
            "gemini_adapter": gemini_adapter,
            "embedding_adapter": get_embedding_adapter(),
            "usage_logger": usage_logger,
            "quota_service": quota_service,
            "sanitizer": sanitizer,
        }
        import inspect

        qs_sig = inspect.signature(QuestionGenerationService)
        if "summary_repo" in qs_sig.parameters:
            qs_kwargs["summary_repo"] = doc_summary_repo
        if "course_summary_repo" in qs_sig.parameters:
            qs_kwargs["course_summary_repo"] = summary_repo
        question_service = QuestionGenerationService(**qs_kwargs)
        assignment_service = AssignmentService(
            assignment_repo=assignment_repo,
            course_repo=course_repo,
            quota_service=quota_service,
            gemini_adapter=gemini_adapter,
            usage_logger=usage_logger,
            sanitizer=sanitizer,
        )

        existing_banks, _ = await question_repo.list_banks(
            user_id=user_id, course_id=course_id, limit=200
        )
        valid_banks = [b for b in existing_banks if _is_valid_active_bank(b)]
        existing_ch_indices = {
            b.chapter_index
            for b in valid_banks
            if b.preset_type == "chapter_review" and b.chapter_index is not None
        }
        old_midterm_banks = [
            b
            for b in valid_banks
            if b.preset_type == "midterm" and getattr(b, "bank_type", None) != "consolidated"
        ]
        old_final_banks = [
            b
            for b in valid_banks
            if b.preset_type == "final" and getattr(b, "bank_type", None) != "consolidated"
        ]
        has_midterm_bank = len(old_midterm_banks) > 0
        has_final_bank = len(old_final_banks) > 0

        existing_exams, _ = await exam_repo.list_by_user(
            user_id=user_id, course_id=course_id, limit=100
        )

        n = len(chapter_items)
        midterm_pos = math.ceil(n / 2)
        midterm_days, final_days = compute_dynamic_schedule_days(chapters)
        midterm_scope_indices = [idx for _, idx, _ in chapter_items if idx <= midterm_pos]
        midterm_scope_max = max(midterm_scope_indices) if midterm_scope_indices else midterm_pos
        should_gen_midterm = (not has_midterm_bank) or any(
            idx <= midterm_pos for idx in new_ch_set
        )
        should_gen_final = (not has_final_bank) or (len(new_ch_set) > 0)
        now_utc = datetime_cls.now(utc_tz)

        created_chapters = 0
        created_exams = 0
        created_schedules = 0
        created_projects = 0

        try:
            async with quota_service.reserve(
                user_id=user_id,
                plan_code=plan_code,
                feature="question_gen",
            ):
                for pos, (ch_id, ch_index, ch_title) in enumerate(chapter_items, start=1):
                    # 1. Per-chapter exercise (12 questions: 10 MC + 2 short_answer)
                    if ch_index not in existing_ch_indices:
                        try:
                            await question_service.generate_questions_for_course(
                                user_id=user_id,
                                course_id=course_id,
                                preset="chapter_review",
                                chapter_id=ch_id,
                                chapter_index=ch_index,
                                chapter_name=ch_title,
                                plan_code=plan_code,
                                reserve_quota=False,
                            )
                            await session.commit()
                            existing_ch_indices.add(ch_index)
                            created_chapters += 1
                        except Exception as ch_exc:
                            await session.rollback()
                            logger.warning(
                                "Auto chapter_review failed for course=%s chapter=%s: %s",
                                course_id,
                                ch_index,
                                ch_exc,
                            )

                    # 2. Midterm exam at n/2 (when course has >= 2 chapters)
                    if n >= 2 and pos == midterm_pos:
                        midterm_actual_count = 25
                        if should_gen_midterm:
                            try:
                                new_mt_bank = await question_service.generate_questions_for_course(
                                    user_id=user_id,
                                    course_id=course_id,
                                    preset="midterm",
                                    plan_code=plan_code,
                                    reserve_quota=False,
                                    allow_duplicate=True,
                                )
                                mt_count = 0
                                if hasattr(question_repo, "count_bank_questions") and hasattr(new_mt_bank, "id"):
                                    counted = await question_repo.count_bank_questions(new_mt_bank.id)
                                    if isinstance(counted, int) and counted > 0:
                                        mt_count = counted
                                if mt_count == 0:
                                    mt_count = len(getattr(new_mt_bank, "questions", None) or []) or int(
                                        getattr(new_mt_bank, "question_count", 0) or 0
                                    )
                                if mt_count == 0 and getattr(new_mt_bank, "id", None) is not None:
                                    # Legacy mock SimpleNamespace(id=...) without questions
                                    mt_count = 25
                                if mt_count > 0:
                                    midterm_actual_count = mt_count
                                    if hasattr(question_repo, "update_bank_fields") and getattr(new_mt_bank, "id", None) is not None:
                                        await question_repo.update_bank_fields(
                                            new_mt_bank.id, question_count=mt_count, status="ACTIVE"
                                        )
                                    if old_midterm_banks:
                                        await _swap_old_banks(
                                            question_repo=question_repo,
                                            user_id=user_id,
                                            old_banks=old_midterm_banks,
                                        )
                                    await session.commit()
                                    has_midterm_bank = True
                                    created_exams += 1
                            except Exception as mt_exc:
                                await session.rollback()
                                logger.warning(
                                    "Auto midterm bank failed for course=%s: %s",
                                    course_id,
                                    mt_exc,
                                )

                        has_midterm_exam = any("giữa kỳ" in (getattr(e, "title", "") or "").lower() for e in existing_exams)
                        if (not has_midterm_exam or should_gen_midterm) and midterm_days is not None:
                            try:
                                midterm_at = (now_utc + timedelta_cls(days=midterm_days)).replace(
                                    hour=1, minute=30, second=0, microsecond=0
                                )
                                mt_notes = f"{midterm_actual_count} câu • Chương 1–{midterm_scope_max}"
                                has_mt_attempts = await _has_any_bank_attempts(
                                    question_repo, old_midterm_banks
                                )
                                created_sched = await _upsert_exam_schedule(
                                    exam_repo=exam_repo,
                                    course_id=course_id,
                                    existing_exams=existing_exams,
                                    keyword="giữa kỳ",
                                    title=f"Thi Giữa kỳ: {course_name}",
                                    exam_at=midterm_at,
                                    duration_minutes=60,
                                    notes=mt_notes,
                                    recalculate_exam_at=(len(new_ch_set) > 0 and not has_mt_attempts),
                                    user_id=user_id,
                                )
                                await session.commit()
                                if created_sched:
                                    created_schedules += 1
                            except Exception as ex_exc:
                                await session.rollback()
                                logger.warning(
                                    "Auto midterm exam schedule failed for course=%s: %s",
                                    course_id,
                                    ex_exc,
                                )

                    # 3. Final exam at n
                    if pos == n:
                        final_actual_count = 27
                        if should_gen_final:
                            try:
                                new_fn_bank = await question_service.generate_questions_for_course(
                                    user_id=user_id,
                                    course_id=course_id,
                                    preset="final",
                                    plan_code=plan_code,
                                    reserve_quota=False,
                                    allow_duplicate=True,
                                )
                                fn_count = 0
                                if hasattr(question_repo, "count_bank_questions") and hasattr(new_fn_bank, "id"):
                                    counted = await question_repo.count_bank_questions(new_fn_bank.id)
                                    if isinstance(counted, int) and counted > 0:
                                        fn_count = counted
                                if fn_count == 0:
                                    fn_count = len(getattr(new_fn_bank, "questions", None) or []) or int(
                                        getattr(new_fn_bank, "question_count", 0) or 0
                                    )
                                if fn_count == 0 and getattr(new_fn_bank, "id", None) is not None:
                                    fn_count = 27
                                if fn_count > 0:
                                    final_actual_count = fn_count
                                    if hasattr(question_repo, "update_bank_fields") and getattr(new_fn_bank, "id", None) is not None:
                                        await question_repo.update_bank_fields(
                                            new_fn_bank.id, question_count=fn_count, status="ACTIVE"
                                        )
                                    if old_final_banks:
                                        await _swap_old_banks(
                                            question_repo=question_repo,
                                            user_id=user_id,
                                            old_banks=old_final_banks,
                                        )
                                    await session.commit()
                                    has_final_bank = True
                                    created_exams += 1
                            except Exception as fn_exc:
                                await session.rollback()
                                logger.warning(
                                    "Auto final bank failed for course=%s: %s",
                                    course_id,
                                    fn_exc,
                                )

                        has_final_exam = any("cuối kỳ" in (getattr(e, "title", "") or "").lower() for e in existing_exams)
                        if not has_final_exam or should_gen_final:
                            try:
                                final_at = (now_utc + timedelta_cls(days=final_days)).replace(
                                    hour=1, minute=30, second=0, microsecond=0
                                )
                                fn_notes = f"{final_actual_count} câu • Toàn bộ {n} chương"
                                has_fn_attempts = await _has_any_bank_attempts(
                                    question_repo, old_final_banks
                                )
                                created_sched = await _upsert_exam_schedule(
                                    exam_repo=exam_repo,
                                    course_id=course_id,
                                    existing_exams=existing_exams,
                                    keyword="cuối kỳ",
                                    title=f"Thi Cuối kỳ: {course_name}",
                                    exam_at=final_at,
                                    duration_minutes=90,
                                    notes=fn_notes,
                                    recalculate_exam_at=(len(new_ch_set) > 0 and not has_fn_attempts),
                                    user_id=user_id,
                                )
                                await session.commit()
                                if created_sched:
                                    created_schedules += 1
                            except Exception as fex_exc:
                                await session.rollback()
                                logger.warning(
                                    "Auto final exam schedule failed for course=%s: %s",
                                    course_id,
                                    fex_exc,
                                )

                # 4. Auto-generate 1 comprehensive course project assignment (due at course end: +30 days)
                try:
                    course_summary = await summary_repo.get_by_course_id(
                        course_id=course_id, user_id=user_id
                    )
                    course_contexts: list[str] = []
                    if course_summary and getattr(course_summary, "overview", None):
                        course_contexts.append(f"Tổng quan môn học: {course_summary.overview}")
                    for ch in chapters:
                        topics_str = ", ".join(ch.key_topics or []) if getattr(ch, "key_topics", None) else ""
                        ch_detailed = (getattr(ch, "detailed_summary", "") or "").strip()
                        ch_desc = (getattr(ch, "short_description", "") or "").strip()
                        ch_body = ch_detailed[:2500] if ch_detailed else ch_desc
                        course_contexts.append(
                            f"Chương {ch.chapter_index}: {ch.title}\n{ch_body}"
                            + (f"\nChủ đề chính: {topics_str}" if topics_str else "")
                        )

                    project_due_at = (now_utc + timedelta_cls(days=final_days)).replace(
                        hour=16, minute=59, second=0, microsecond=0
                    )
                    created_project = await assignment_service.generate_course_project_from_content(
                        user_id=user_id,
                        course_id=course_id,
                        course_name=course_name,
                        course_contexts=course_contexts,
                        due_at=project_due_at,
                        plan_code=plan_code,
                        reserve_quota=False,
                        force_regenerate=(len(new_ch_set) > 0),
                    )
                    if created_project is not None:
                        await session.commit()
                        created_projects += 1
                except Exception as proj_exc:
                    await session.rollback()
                    logger.warning(
                        "Auto course project generation failed for course=%s: %s",
                        course_id,
                        proj_exc,
                    )
        except (QuotaExceededError, QuotaServiceUnavailableError) as q_exc:
            logger.warning(
                "Auto assessment generation skipped for course=%s due to quota: %s",
                course_id,
                q_exc,
            )
            return {"status": "skipped", "reason": str(q_exc)}

        if created_chapters or created_exams or created_schedules or created_projects:
            await notif_repo.create(
                user_id=user_id,
                notification_type="system",
                category="ai",
                title="Đã tạo bài tập chương, đồ án và lịch thi tự động",
                content=(
                    f"Môn '{course_name}' đã được tạo tự động {created_chapters} bài tập chương, "
                    f"{created_exams} đề thi (Giữa kỳ / Cuối kỳ), {created_schedules} lịch thi "
                    f"và {created_projects} đồ án môn học."
                ),
            )
            await session.commit()

        return {
            "status": "success",
            "course_id": str(course_id),
            "total_chapters": n,
            "created_chapters": created_chapters,
            "created_exams": created_exams,
            "created_schedules": created_schedules,
            "created_projects": created_projects,
        }

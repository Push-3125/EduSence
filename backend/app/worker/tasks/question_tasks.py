"""Background Celery task for course question consolidation and semantic deduplication."""

from __future__ import annotations

import asyncio
import logging
import math
import uuid
from typing import Any

from app.core.database import async_session_factory
from app.providers.embedding_adapter import get_embedding_adapter
from app.repositories.course_repo import CourseRepository
from app.repositories.notification_repo import NotificationRepository
from app.repositories.question_repo import QuestionRepository
from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


@celery_app.task(
    name="app.worker.tasks.question.consolidate_course_questions",
    bind=True,
    max_retries=2,
    default_retry_delay=60,
)
def consolidate_course_questions_task(
    self: Any,
    course_id_str: str,
    user_id_str: str,
) -> dict[str, Any]:
    """Consolidate accumulated course questions and deduplicate semantically."""
    try:
        return asyncio.run(_run_consolidation(course_id_str, user_id_str))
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
        missing_embeddings = [q for q in questions if not q.question_embedding]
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
            if q_i.id in eliminated_ids or not q_i.question_embedding:
                continue
            for j in range(i + 1, n):
                q_j = questions[j]
                if q_j.id in eliminated_ids or not q_j.question_embedding:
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
            preset_type="final",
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
                "question_embedding": q.question_embedding,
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

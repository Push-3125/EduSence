import asyncio
import uuid
import app.repositories.chat_repo  # noqa: F401
from app.repositories.user_repo import User
from app.core.database import async_session_factory
from app.repositories.practice_repo import PracticeRepository, PracticeAnswerResult
from app.repositories.question_repo import QuestionRepository, Question
from app.providers.gemini_adapter import get_gemini_adapter
from app.providers.usage_logger import AIUsageLogger
from app.repositories.ai_usage_repo import AIUsageRepository
from app.services.quota_service import get_quota_service
from app.services.sanitizer import get_prompt_sanitizer
from app.services.grading_service import GradingService
from sqlalchemy import select

async def verify():
    async with async_session_factory() as session:
        stmt = (
            select(Question)
            .join(PracticeAnswerResult, PracticeAnswerResult.question_id == Question.id)
            .where(PracticeAnswerResult.feedback.like('%không được hỗ trợ%'))
        )
        q = (await session.execute(stmt)).scalars().first()
        if not q:
            print("No previously unsupported question found.")
            return

        print(f"Target question ID: {q.id}")
        print(f"Question Type: '{q.question_type}'")
        print(f"Content: {q.content[:80]}...")
        print(f"Correct answer: {q.correct_answer[:80]}...")

        practice_repo = PracticeRepository(session)
        question_repo = QuestionRepository(session)
        usage_repo = AIUsageRepository(session)
        grading_svc = GradingService(
            practice_repo=practice_repo,
            question_repo=question_repo,
            gemini_adapter=get_gemini_adapter(),
            quota_service=get_quota_service(),
            usage_logger=AIUsageLogger(usage_repo),
            sanitizer=get_prompt_sanitizer(),
        )

        user_stmt = select(User)
        user = (await session.execute(user_stmt)).scalars().first()
        user_id = user.id if user else uuid.uuid4()

        # 1. Deterministic match test
        is_exact = grading_svc._is_short_answer_exact_match(q.correct_answer, q.correct_answer)
        print(f"1. Exact match test against itself: {is_exact}")

        # 2. Empty answer evaluation
        empty_res = await grading_svc._evaluate_single_essay_question(
            q=q,
            student_ans="",
            max_score_per_q=10.0,
            user_id=user_id,
            plan_code="free",
            is_short_answer=True,
        )
        print(f"2. Empty answer score: {empty_res['score']}/10.0")
        print(f"   Feedback: {empty_res['feedback']}")
        print(f"   Grader: {empty_res['grader_model']}")

        # 3. AI semantic grading evaluation with actual student conceptual response
        sample_conceptual_answer = "Vận dụng chủ nghĩa Mác-Lênin vào hoàn cảnh Việt Nam kết hợp truyền thống tốt đẹp của dân tộc."
        ai_res = await grading_svc._evaluate_single_essay_question(
            q=q,
            student_ans=sample_conceptual_answer,
            max_score_per_q=10.0,
            user_id=user_id,
            plan_code="free",
            is_short_answer=True,
        )
        print(f"3. Conceptual answer score: {ai_res['score']}/10.0")
        print(f"   Feedback: {ai_res['feedback']}")
        print(f"   Rationale: {ai_res['rationale']}")
        print(f"   Grader: {ai_res['grader_model']}")
        print(f"   Rubric criteria count: {len(ai_res['rubric_breakdown'])}")

if __name__ == "__main__":
    asyncio.run(verify())

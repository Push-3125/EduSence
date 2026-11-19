import asyncio
from app.core.database import async_session_factory
from app.repositories.practice_repo import PracticeAnswerResult, PracticeAttempt
from app.repositories.question_repo import Question
from sqlalchemy import select

async def check():
    async with async_session_factory() as session:
        # Check answer results with unsupported feedback
        stmt = (
            select(PracticeAnswerResult, Question)
            .join(Question, PracticeAnswerResult.question_id == Question.id)
            .where(PracticeAnswerResult.feedback.like("%không được hỗ trợ%"))
        )
        res = (await session.execute(stmt)).all()
        print(f"Total unsupported answer results found: {len(res)}")
        for ans, q in res[:10]:
            print(f"- Question ID: {q.id}, Type: '{q.question_type}', Content: '{q.content[:60]}...'")
            print(f"  Answer: '{ans.answer_text}', Feedback: '{ans.feedback}', Grader: '{ans.grader_model}'")

        # Also check all question types currently in questions table
        stmt_types = select(Question.question_type).distinct()
        q_types = (await session.execute(stmt_types)).scalars().all()
        print(f"Distinct question types in DB: {q_types}")

        # Check all practice attempts and their statuses
        stmt_attempts = select(PracticeAttempt.status).distinct()
        att_statuses = (await session.execute(stmt_attempts)).scalars().all()
        print(f"Distinct attempt statuses in DB: {att_statuses}")

if __name__ == "__main__":
    asyncio.run(check())

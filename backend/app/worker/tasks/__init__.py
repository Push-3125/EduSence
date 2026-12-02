"""Background Celery tasks package for EduSense."""

from app.worker.tasks.document_tasks import (
    ingest_document_task,
    reembed_missing_vectors_task,
    scan_stuck_document_tasks,
)
from app.worker.tasks.downgrade_task import scan_and_downgrade_expired_subscriptions
from app.worker.tasks.email_tasks import send_email_task
from app.worker.tasks.payment_tasks import scan_and_retry_webhook_events
from app.worker.tasks.plan_tasks import generate_study_plan_task
from app.worker.tasks.practice_tasks import grade_essay_attempt_task
from app.worker.tasks.question_tasks import (
    consolidate_course_questions_task,
    generate_course_assessments_task,
    generate_question_bank_task,
)
from app.worker.tasks.reminder_tasks import scan_upcoming_exam_reminders
from app.worker.tasks.summary_tasks import generate_summary_task

__all__ = [
    "consolidate_course_questions_task",
    "generate_course_assessments_task",
    "generate_question_bank_task",
    "generate_study_plan_task",
    "generate_summary_task",
    "grade_essay_attempt_task",
    "ingest_document_task",
    "reembed_missing_vectors_task",
    "scan_and_downgrade_expired_subscriptions",
    "scan_and_retry_webhook_events",
    "scan_stuck_document_tasks",
    "scan_upcoming_exam_reminders",
    "send_email_task",
]

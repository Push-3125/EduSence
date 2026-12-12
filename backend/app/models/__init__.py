"""EduSense SQLAlchemy ORM models registry (48 domain tables)."""

from app.core.database import Base
from app.models.ai_usage import AIUsageLog
from app.models.audit import AuditSecurityEvent, LoginAttempt, SystemSetting
from app.models.batch_checkpoint import BatchJobCheckpoint
from app.models.chapter import ChapterMatchSuggestion, CourseChapter
from app.models.chat import AIConversation, AIMessage
from app.models.chunk import DocumentChunk
from app.models.citation import AnswerCitation
from app.models.clo import ChapterCLOMapping, CourseCLO
from app.models.course import Course
from app.models.course_summary import CourseSummary
from app.models.document import Document
from app.models.exam import Exam
from app.models.job import BackgroundJob, TaskIdempotency
from app.models.notebook_mapping import CourseNotebookMapping
from app.models.notification import Notification
from app.models.payment import PaymentTransaction, PaymentWebhookEvent, Subscription
from app.models.practice import AttemptFile, PracticeAnswerResult, PracticeAttempt
from app.models.progress import CourseProgress
from app.models.question import Question, QuestionBank, QuestionBankItem, UserQuestionHistory
from app.models.quota import AIQuota, QuotaPolicy
from app.models.schedule import ClassSchedule, ClassSession
from app.models.study_plan import StudyPlan, StudyPlanItem
from app.models.summary import DocumentSummary
from app.models.tag import DocumentTag, Tag
from app.models.user import RefreshSession, Role, SubscriptionPlan, User, UserProfile, UserRole, VerificationToken
from app.models.weakness import UserWeaknessProfile

__all__ = [
    "Base",
    "AIUsageLog",
    "AuditSecurityEvent",
    "LoginAttempt",
    "SystemSetting",
    "BatchJobCheckpoint",
    "ChapterMatchSuggestion",
    "CourseChapter",
    "AIConversation",
    "AIMessage",
    "DocumentChunk",
    "AnswerCitation",
    "CourseCLO",
    "ChapterCLOMapping",
    "Course",
    "CourseSummary",
    "Document",
    "Exam",
    "BackgroundJob",
    "TaskIdempotency",
    "CourseNotebookMapping",
    "Notification",
    "Subscription",
    "PaymentTransaction",
    "PaymentWebhookEvent",
    "PracticeAttempt",
    "PracticeAnswerResult",
    "AttemptFile",
    "CourseProgress",
    "QuestionBank",
    "Question",
    "QuestionBankItem",
    "UserQuestionHistory",
    "QuotaPolicy",
    "AIQuota",
    "ClassSchedule",
    "ClassSession",
    "StudyPlan",
    "StudyPlanItem",
    "DocumentSummary",
    "Tag",
    "DocumentTag",
    "SubscriptionPlan",
    "User",
    "UserProfile",
    "Role",
    "UserRole",
    "RefreshSession",
    "VerificationToken",
    "UserWeaknessProfile",
]

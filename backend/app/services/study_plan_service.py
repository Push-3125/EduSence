"""AI Study & Revision Plan Generation Service (TASK-M5-05 / US 2.16).

Adheres strictly to EduSense Invariants:
- Invariant 2 (Layering): Router -> Service -> Repository. No repositories imported in routers.
- Invariant 4 (Central LLM): Gemini called only via GeminiAdapter.agenerate_structured.
- Invariant 6 (Tenant Isolation): All plans and items strictly filtered by user_id.
- Invariant 7 (Quota & Telemetry): Atomic quota reservation via quota_service.reserve;
  telemetry logged via usage_logger.log_ai_call without plain prompt persistence.
- Invariant 13 (Untrusted Context Fencing): Prompts fenced via PromptSanitizer.
- Database Constraints: Respects all check constraints on study_plans & study_plan_items.
"""

from __future__ import annotations

import logging
import time as py_time
import uuid
from datetime import UTC, date, datetime, time, timedelta, timezone
from typing import Annotated, Any

from fastapi import Depends
from pydantic import BaseModel, Field

from app.core.prompts import AI_JSON_FORMAT_INSTRUCTIONS, AI_OUTPUT_FORMAT_INSTRUCTIONS
from app.providers.gemini_adapter import (
    GeminiAdapter,
    get_gemini_adapter,
)
from app.providers.usage_logger import (
    AIUsageLogger,
    get_ai_usage_logger,
)
from app.repositories.chapter_repo import ChapterRepository
from app.repositories.job_repo import (
    JobRepository,
    get_job_repo,
)
from app.repositories.practice_repo import PracticeRepository
from app.repositories.study_plan_repo import (
    StudyPlanRepository,
    get_study_plan_repo,
)
from app.repositories.summary_repo import SummaryRepository
from app.services.calendar_service import (
    CalendarService,
    CalendarServiceError,
    get_calendar_service,
)
from app.services.quota_service import (
    AIQuotaService,
    QuotaExceededError,
    QuotaServiceUnavailableError,
    get_quota_service,
)
from app.services.sanitizer import (
    PromptSanitizer,
    get_prompt_sanitizer,
)

logger = logging.getLogger("edusense.services.study_plan")
VN_TZ = timezone(timedelta(hours=7))


# ---------------------------------------------------------------------------
# Domain Exceptions
# ---------------------------------------------------------------------------


class StudyPlanServiceError(Exception):
    """Base exception for study plan service domain errors."""


class StudyPlanNotFoundError(StudyPlanServiceError):
    """Raised when a study plan or item is not found or not owned by user."""


class InvalidPlanDateError(StudyPlanServiceError):
    """Raised when plan end_date < start_date or date range is invalid."""


# ---------------------------------------------------------------------------
# Pydantic Schemas for Structured LLM Generation
# ---------------------------------------------------------------------------


class GeneratedPlanItem(BaseModel):
    """Một buổi tự học/chặng ôn tập được sinh tự động bởi Gemini."""

    title: str = Field(
        ...,
        description="Tiêu đề hành động ngắn gọn, rõ ràng của chặng học tập bằng TIẾNG VIỆT (ví dụ: 'Hệ thống hóa kiến thức Chương 1', 'Luyện giải đề thi giữa kỳ')",
    )
    description: str | None = Field(
        default=None,
        description="Mô tả chi tiết nội dung, các chủ đề, tài liệu và nhiệm vụ ôn tập cần hoàn thành bằng TIẾNG VIỆT",
    )
    day_offset: int = Field(
        ..., ge=0, description="Độ lệch ngày so với ngày bắt đầu (0 = ngày bắt đầu start_date)"
    )
    start_time: str = Field(
        default="09:00",
        description="Scheduled start time of the session in 24-hour format HH:MM (e.g. '09:00', '14:30')",
    )
    duration_minutes: int = Field(
        default=60, ge=15, le=480, description="Thời lượng buổi học tính bằng phút"
    )
    course_name: str | None = Field(
        default=None, description="Tên môn học hoặc mã học phần liên quan nếu có"
    )


class GeneratedPlanOutput(BaseModel):
    """Cấu trúc toàn bộ kế hoạch học tập do Gemini xây dựng."""

    plan_name: str = Field(
        ...,
        description="Tên kế hoạch học tập súc tích, mang tính học thuật bằng TIẾNG VIỆT (ví dụ: 'Lộ trình ôn thi môn Tư tưởng Hồ Chí Minh')",
    )
    rationale: str = Field(
        ...,
        description="Lời giải thích sư phạm chi tiết bằng TIẾNG VIỆT về cách phân bổ thời gian, giải tỏa áp lực và cân bằng giữa lịch học với hạn thi",
    )
    items: list[GeneratedPlanItem] = Field(
        default_factory=list, description="Danh sách các chặng học tập ôn luyện"
    )


# ---------------------------------------------------------------------------
# Data Transfer Objects (DTOs)
# ---------------------------------------------------------------------------


class StudyPlanItemDTO(BaseModel):
    """Decoupled Data Transfer Object for a study plan item."""

    id: uuid.UUID
    study_plan_id: uuid.UUID
    course_id: uuid.UUID | None = None
    title: str
    description: str | None = None
    scheduled_start: datetime
    scheduled_end: datetime | None = None
    status: str = "pending"
    completed_at: datetime | None = None
    accepted_at: datetime | None = None
    display_order: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

    @classmethod
    def from_orm(cls, obj: Any) -> StudyPlanItemDTO:
        """Create DTO from ORM model or mapping."""
        return cls.model_validate(obj)


class StudyPlanDTO(BaseModel):
    """Decoupled Data Transfer Object for a full study plan."""

    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    description: str | None = None
    start_date: date
    end_date: date
    status: str = "draft"
    generated_by_ai: bool = False
    created_at: datetime
    updated_at: datetime
    items: list[StudyPlanItemDTO] = Field(default_factory=list)

    model_config = {"from_attributes": True}

    @classmethod
    def from_orm(cls, obj: Any) -> StudyPlanDTO:
        """Create DTO from ORM model or mapping."""
        return cls.model_validate(obj)


# ---------------------------------------------------------------------------
# Service Implementation
# ---------------------------------------------------------------------------


class StudyPlanService:
    """Service orchestrating AI study plan generation and CRUD operations."""

    def __init__(
        self,
        study_plan_repo: StudyPlanRepository,
        calendar_service: CalendarService,
        gemini_adapter: GeminiAdapter,
        sanitizer: PromptSanitizer,
        quota_service: AIQuotaService,
        usage_logger: AIUsageLogger,
        job_repo: JobRepository | None = None,
        chapter_repo: ChapterRepository | None = None,
        practice_repo: PracticeRepository | None = None,
        summary_repo: SummaryRepository | None = None,
    ) -> None:
        self.study_plan_repo = study_plan_repo
        self.calendar_service = calendar_service
        self.gemini_adapter = gemini_adapter
        self.sanitizer = sanitizer
        self.quota_service = quota_service
        self.usage_logger = usage_logger
        self.job_repo = job_repo
        self.chapter_repo = chapter_repo
        self.practice_repo = practice_repo
        self.summary_repo = summary_repo

    async def _collect_weak_area_summary_contexts(
        self,
        user_id: uuid.UUID,
        course_ids: list[uuid.UUID],
    ) -> list[str]:
        """Read latest chapter/document summaries for weak areas from graded attempts & active courses."""
        contexts: list[str] = []
        seen_keys: set[str] = set()

        if self.practice_repo is not None and hasattr(self.practice_repo, "list_attempts"):
            try:
                attempts, _ = await self.practice_repo.list_attempts(
                    user_id=user_id,
                    skip=0,
                    limit=20,
                )
                for att in attempts or []:
                    if getattr(att, "status", None) != "graded":
                        continue
                    bank = getattr(att, "bank", None)
                    b_course_id = getattr(bank, "course_id", None) if bank is not None else None
                    b_doc_id = getattr(bank, "document_id", None) if bank is not None else None
                    b_ch_idx = getattr(bank, "chapter_index", None) if bank is not None else None
                    q_map = {
                        q.id: q
                        for q in (getattr(bank, "questions", None) or [])
                    }
                    for res in getattr(att, "results", None) or []:
                        mx = float(getattr(res, "max_score", 0.0) or 0.0)
                        sc = float(getattr(res, "score", 0.0) or 0.0)
                        if mx <= 0 or (sc / mx) >= 0.7:
                            continue
                        q_obj = q_map.get(getattr(res, "question_id", None))
                        c_id = (getattr(q_obj, "course_id", None) if q_obj else None) or b_course_id
                        ch_id = getattr(q_obj, "chapter_id", None) if q_obj else None
                        ch_idx = (
                            getattr(q_obj, "chapter_index", None)
                            if (q_obj and getattr(q_obj, "chapter_index", None) is not None)
                            else b_ch_idx
                        )

                        resolved_ch = None
                        if self.chapter_repo is not None and c_id is not None:
                            if ch_id is not None and hasattr(self.chapter_repo, "get_by_course_and_id"):
                                resolved_ch = await self.chapter_repo.get_by_course_and_id(
                                    course_id=c_id,
                                    chapter_id=ch_id,
                                    user_id=user_id,
                                )
                            if (
                                resolved_ch is None
                                and ch_idx is not None
                                and hasattr(self.chapter_repo, "get_by_course_and_index")
                            ):
                                resolved_ch = await self.chapter_repo.get_by_course_and_index(
                                    course_id=c_id,
                                    chapter_index=ch_idx,
                                    user_id=user_id,
                                )

                        if resolved_ch is not None:
                            dedup_k = f"ch:{resolved_ch.id}"
                            if dedup_k not in seen_keys:
                                seen_keys.add(dedup_k)
                                md = (
                                    getattr(resolved_ch, "detailed_summary", None)
                                    or getattr(resolved_ch, "short_description", None)
                                    or ""
                                ).strip()
                                if md:
                                    contexts.append(
                                        f"[GỢI Ý ÔN PHẦN YẾU — Chương {resolved_ch.chapter_index}: {resolved_ch.title}]\n"
                                        f"Nội dung tóm tắt mới nhất cần ôn kỹ:\n{md[:800]}"
                                    )
                            continue

                        if (
                            b_doc_id is not None
                            and self.summary_repo is not None
                            and hasattr(self.summary_repo, "get_latest_for_document")
                        ):
                            dedup_k = f"doc:{b_doc_id}"
                            if dedup_k not in seen_keys:
                                seen_keys.add(dedup_k)
                                doc_sum = await self.summary_repo.get_latest_for_document(
                                    document_id=b_doc_id,
                                    user_id=user_id,
                                )
                                if doc_sum is not None and getattr(doc_sum, "content", None):
                                    contexts.append(
                                        f"[GỢI Ý ÔN PHẦN YẾU — Tài liệu {getattr(bank, 'name', '')}]\n"
                                        f"Nội dung tóm tắt mới nhất cần ôn kỹ:\n{doc_sum.content.strip()[:800]}"
                                    )
            except Exception as exc:
                logger.debug("Failed to collect weak-area attempt summaries: %s", exc)

        # Also include inline-edited chapter summaries from the student's active courses
        if self.chapter_repo is not None and hasattr(self.chapter_repo, "list_by_course"):
            for c_id in course_ids[:5]:
                try:
                    chapters = await self.chapter_repo.list_by_course(
                        course_id=c_id,
                        user_id=user_id,
                    )
                    for ch in chapters or []:
                        dedup_k = f"ch:{ch.id}"
                        if dedup_k in seen_keys:
                            continue
                        if bool(getattr(ch, "is_edited", False)) and getattr(ch, "detailed_summary", None):
                            seen_keys.add(dedup_k)
                            contexts.append(
                                f"[TÓM TẮT TRỌNG TÂM ĐÃ CHỈNH SỬA — Chương {ch.chapter_index}: {ch.title}]\n"
                                f"{ch.detailed_summary.strip()[:600]}"
                            )
                except Exception as exc:
                    logger.debug("Failed to load edited chapters for study plan course %s: %s", c_id, exc)

        return contexts[:10]

    async def enqueue_ai_study_plan(
        self,
        user_id: uuid.UUID,
        name: str | None,
        start_date: date,
        end_date: date,
        target_goals: str | None = None,
        plan_code: str = "free",
    ) -> uuid.UUID:
        """Enqueue an asynchronous background task to generate study plan via Celery."""
        if end_date < start_date:
            raise InvalidPlanDateError(
                f"Invalid date range: end_date ({end_date}) must be on or after start_date ({start_date})."
            )

        if not self.job_repo:
            raise StudyPlanServiceError("Job repository is not configured for asynchronous execution.")

        job = await self.job_repo.create_job(
            user_id=user_id,
            job_type="study_plan_generation",
        )
        await self.job_repo.session.commit()

        from app.worker.tasks.plan_tasks import generate_study_plan_task

        generate_study_plan_task.delay(
            job_id=str(job.id),
            user_id=str(user_id),
            name=name,
            start_date_str=start_date.isoformat(),
            end_date_str=end_date.isoformat(),
            target_goals=target_goals,
            plan_code=plan_code,
        )
        return job.id

    async def generate_ai_study_plan(
        self,
        user_id: uuid.UUID,
        name: str | None,
        start_date: date,
        end_date: date,
        target_goals: str | None = None,
        plan_code: str = "free",
    ) -> StudyPlanDTO:
        """Generate an AI-driven study and revision plan adhering to US 2.16."""
        # 1. Domain Validation
        if end_date < start_date:
            raise InvalidPlanDateError(
                f"end_date ({end_date}) cannot be earlier than start_date ({start_date})."
            )

        total_days = (end_date - start_date).days

        # 2. Query Student Academic Commitments for Real Context
        from_dt = datetime.combine(start_date, time.min).replace(tzinfo=UTC)
        to_dt = datetime.combine(end_date, time.max).replace(tzinfo=UTC)

        academic_events_summary: list[str] = []
        course_name_map: dict[str, uuid.UUID] = {}

        try:
            calendar_data = await self.calendar_service.get_aggregated_calendar(
                user_id=user_id,
                from_date=from_dt,
                to_date=to_dt,
            )
            for event in calendar_data.events:
                if event.course_name and event.course_id:
                    course_name_map[event.course_name.strip().lower()] = event.course_id
                if event.course_code and event.course_id:
                    course_name_map[event.course_code.strip().lower()] = event.course_id

                c_name_display = event.course_name or "N/A"
                c_code_display = event.course_code or "N/A"
                academic_events_summary.append(
                    f"[{event.event_type.upper()}] Course: {c_name_display} ({c_code_display}) | "
                    f"Title: {event.title} | Start: {event.start_time.isoformat()} | "
                    f"End: {event.end_time.isoformat() if event.end_time else 'N/A'} | "
                    f"Priority: {event.priority or 'medium'}"
                )
        except (CalendarServiceError, OSError, ValueError, RuntimeError) as exc:
            logger.warning("Failed to query academic calendar for user %s: %s", user_id, exc)

        # Also retrieve student courses for course name matching if possible
        try:
            if hasattr(self.calendar_service, "course_repo"):
                c_repo = self.calendar_service.course_repo
                if hasattr(c_repo, "session") and hasattr(c_repo, "list_all_by_user"):
                    courses = await c_repo.list_all_by_user(user_id=user_id)
                else:
                    courses, _ = await c_repo.list_by_user(user_id=user_id)
                for c in courses:
                    course_name_map[c.name.strip().lower()] = c.id
                    if c.course_code:
                        course_name_map[c.course_code.strip().lower()] = c.id
        except (AttributeError, OSError, ValueError, RuntimeError) as exc:
            logger.debug("Failed to list student courses for study plan: %s", exc)

        unique_course_ids = list(dict.fromkeys(course_name_map.values()))
        weak_summary_contexts = await self._collect_weak_area_summary_contexts(
            user_id=user_id,
            course_ids=unique_course_ids,
        )

        # 3. Prompt Isolation & Fencing (Invariant 13)
        clean_name = self.sanitizer.sanitize_user_input(name or "", strict=False)
        clean_goals = self.sanitizer.sanitize_user_input(target_goals or "", strict=False)

        now_utc = datetime.now(UTC)
        now_vn = now_utc.astimezone(VN_TZ)

        weak_area_clause = (
            "Nếu trong bối cảnh có các mục '[GỢI Ý ÔN PHẦN YẾU ...]' hoặc '[TÓM TẮT TRỌNG TÂM ĐÃ CHỈNH SỬA ...]', BẮT BUỘC ưu tiên xếp các buổi ôn tập củng cố cho các chương/phần yếu đó và trích dẫn sát nội dung từ bản tóm tắt mới nhất vào phần 'description' của chặng học.\n"
            if weak_summary_contexts
            else ""
        )

        system_instruction = (
            "Bạn là trợ lý cố vấn tự học AI của nền tảng EduSense, phục vụ mọi người muốn học (học sinh, sinh viên, người đi làm, người tự học...). "
            "Trong toàn bộ nội dung, luôn xưng hô nhất quán là 'hệ thống' và gọi người học là 'học viên'. "
            "Nhiệm vụ của bạn là xây dựng một lộ trình tự học và ôn tập thực tế, khoa học và phân bổ thời gian hợp lý. "
            f"Thời điểm hiện tại là {now_vn.strftime('%Y-%m-%d %H:%M')} (giờ Việt Nam UTC+7). "
            f"Khoảng thời gian học diễn ra từ {start_date.isoformat()} đến {end_date.isoformat()} (tổng cộng {total_days + 1} ngày). "
            "QUY TẮC THỜI GIAN BẮT BUỘC: Tuyệt đối KHÔNG xếp bất kỳ chặng học nào có thời điểm bắt đầu ở trong quá khứ (trước thời điểm hiện tại). Nếu xếp cho ngày hôm nay, giờ bắt đầu phải sau giờ hiện tại ít nhất 30 phút; nếu hiện tại đã muộn (sau 21:30), hãy xếp từ ngày kế tiếp (day_offset >= 1).\n"
            "Hãy phân tích hạn nộp bài tập/đồ án và lịch kiểm tra của học viên để ưu tiên ôn tập trước các mốc quan trọng.\n"
            f"{weak_area_clause}"
            "QUY TẮC BẮT BUỘC VỀ NGÔN NGỮ & TRÌNH BÀY:\n"
            "TẤT CẢ các trường đầu ra bao gồm 'plan_name', 'rationale', và trong từng chặng ('title', 'description') BẮT BUỘC PHẢI VIẾT HOÀN TOÀN BẰNG TIẾNG VIỆT chuẩn mực, rõ ràng, khuyến khích học viên tự học. Tuyệt đối KHÔNG nhắc đến 'lịch học cố định trên lớp'.\n"
            "Yêu cầu về các chặng học (items) và phần tổng quan (rationale):\n"
            f"1. 'day_offset' phải là số nguyên từ 0 đến {total_days}.\n"
            "2. 'start_time' theo định dạng 24h 'HH:MM' (ví dụ: '09:00', '14:30', '19:00').\n"
            "3. 'duration_minutes' từ 15 đến 240 phút (chuẩn: 45-90 phút).\n"
            "4. 'course_name' lấy đúng tên môn học từ bối cảnh nếu có.\n"
            "5. 'rationale' BẮT BUỘC trình bày có xuống dòng rõ ràng (dùng Markdown: đoạn mở đầu ngắn, tiếp theo là danh sách các giai đoạn bằng gạch đầu dòng '-', cuối cùng xuống dòng nêu phương pháp học & thời lượng mỗi phiên). Tuyệt đối KHÔNG viết dồn toàn bộ vào 1 đoạn văn dài.\n\n"
            f"{AI_OUTPUT_FORMAT_INSTRUCTIONS}\n\n"
            f"{AI_JSON_FORMAT_INSTRUCTIONS}"
        )

        user_content = (
            f"Tên kế hoạch mong muốn: {clean_name or 'Lộ trình tự học & ôn tập cá nhân'}\n"
            f"Mục tiêu học tập: {clean_goals or 'Ôn tập toàn diện chuẩn bị kiểm tra và hoàn thành môn học'}\n"
            f"Khoảng thời gian: từ {start_date.isoformat()} đến {end_date.isoformat()} (tổng cộng {total_days + 1} ngày).\n"
            "Yêu cầu: Hãy xây dựng lộ trình học tập chi tiết bằng TIẾNG VIỆT."
        )

        combined_contexts = [*weak_summary_contexts, *academic_events_summary]
        retrieved_contexts = (
            combined_contexts
            if combined_contexts
            else ["Không có lịch học, bài tập hay lịch thi cố định nào được ghi nhận trong khoảng thời gian này."]
        )

        isolated_prompt = self.sanitizer.build_isolated_prompt(
            system_base=system_instruction,
            user_query=user_content,
            retrieved_contexts=retrieved_contexts,
            strict_check=False,
        )

        # 4. Atomic Quota Reservation & Gemini Generation (Invariant 4 & 7)
        async with self.quota_service.reserve(user_id=user_id, plan_code=plan_code):
            start_perf = py_time.perf_counter()
            structured_plan: GeneratedPlanOutput = (
                await self.gemini_adapter.agenerate_structured(
                    prompt=isolated_prompt.user_content,
                    response_schema=GeneratedPlanOutput,
                    system_instruction=isolated_prompt.system_instruction,
                    temperature=0.2,
                )
            )
            latency_ms = int((py_time.perf_counter() - start_perf) * 1000)

        # 5. Persist Study Plan Header
        resolved_name = (
            name
            or structured_plan.plan_name
            or f"Lộ trình học tập {start_date.isoformat()} đến {end_date.isoformat()}"
        ).strip()
        description = structured_plan.rationale.strip() if structured_plan.rationale else None
        if target_goals and target_goals.strip():
            description = (
                f"{description}\n\nMục tiêu: {target_goals.strip()}"
                if description
                else f"Mục tiêu: {target_goals.strip()}"
            )

        plan = await self.study_plan_repo.create_plan(
            user_id=user_id,
            name=resolved_name,
            start_date=start_date,
            end_date=end_date,
            description=description,
            generated_by_ai=True,
            status="draft",
        )

        # 6. Map and Persist Generated Items
        items_data: list[dict[str, Any]] = []
        raw_items = structured_plan.items or []
        if not raw_items:
            raw_items = [
                GeneratedPlanItem(
                    title=f"Ôn tập kiến thức cơ bản ({clean_name or 'Học phần'})",
                    description="Đọc lại tài liệu trọng tâm và hệ thống hóa lý thuyết cốt lõi.",
                    day_offset=0,
                    start_time="09:00",
                    duration_minutes=60,
                    course_name=None,
                ),
                GeneratedPlanItem(
                    title="Thực hành bài tập và tự kiểm tra",
                    description="Giải các bài tập ví dụ và kiểm tra độ hiểu bài qua bộ câu hỏi.",
                    day_offset=min(2, total_days),
                    start_time="14:00",
                    duration_minutes=90,
                    course_name=None,
                ),
                GeneratedPlanItem(
                    title="Tổng kết và giải đáp thắc mắc cùng EduSense AI",
                    description="Đặt câu hỏi làm rõ các điểm chưa nắm vững và chuẩn bị cho tuần tới.",
                    day_offset=min(5, total_days),
                    start_time="19:30",
                    duration_minutes=60,
                    course_name=None,
                ),
            ]

        for idx, item in enumerate(raw_items):
            # Clamp day_offset to [0, total_days]
            offset = max(0, min(item.day_offset, total_days))
            item_date = start_date + timedelta(days=offset)

            # Parse start_time HH:MM
            hour, minute = 9, 0
            if item.start_time and ":" in item.start_time:
                parts = item.start_time.strip().split(":")
                try:
                    h = int(parts[0])
                    m = int(parts[1])
                    if 0 <= h < 24 and 0 <= m < 60:
                        hour, minute = h, m
                except (ValueError, IndexError):
                    hour, minute = 9, 0

            sched_start = datetime.combine(
                item_date, time(hour, minute), tzinfo=VN_TZ
            ).astimezone(UTC)

            # Never schedule sessions in the past when the plan window covers today/future
            if end_date >= now_vn.date() and sched_start < now_utc:
                rounded_minute = ((now_vn.minute // 15) + 1) * 15
                min_future_vn = now_vn.replace(second=0, microsecond=0) + timedelta(
                    minutes=(rounded_minute - now_vn.minute) + 15
                )
                if min_future_vn.date() == item_date and min_future_vn.hour < 22:
                    sched_start = min_future_vn.astimezone(UTC)
                elif item_date + timedelta(days=1) <= end_date:
                    next_day = item_date + timedelta(days=1)
                    sched_start = datetime.combine(
                        next_day, time(8, 30), tzinfo=VN_TZ
                    ).astimezone(UTC)
                else:
                    sched_start = min_future_vn.astimezone(UTC)

            duration_mins = max(15, min(item.duration_minutes or 60, 480))
            sched_end = sched_start + timedelta(minutes=duration_mins)

            # Map course_id if course_name is recognized
            matched_course_id: uuid.UUID | None = None
            if item.course_name and item.course_name.strip().lower() in course_name_map:
                matched_course_id = course_name_map[item.course_name.strip().lower()]

            items_data.append(
                {
                    "course_id": matched_course_id,
                    "title": item.title.strip() if item.title else f"Study Session {idx + 1}",
                    "description": item.description.strip() if item.description else None,
                    "scheduled_start": sched_start,
                    "scheduled_end": sched_end,
                    "status": "pending",
                    "accepted_at": None,
                    "completed_at": None,
                    "display_order": idx,
                }
            )

        created_items: list[Any] = []
        if items_data:
            created_items = await self.study_plan_repo.add_items(
                plan_id=plan.id, items_data=items_data
            )

        # 7. Record Telemetry (Invariant 4 & 7)
        prompt_tokens = max(1, len(isolated_prompt.user_content.split()))
        completion_tokens = max(1, len(str(structured_plan.model_dump()).split()))
        total_tokens = prompt_tokens + completion_tokens

        await self.usage_logger.log_ai_call(
            user_id=user_id,
            feature="study_plan",
            model_name=self.gemini_adapter.model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            latency_ms=latency_ms,
            request_status="success",
        )

        # 8. Build DTO directly when backed by real DB session, else reload via repository
        if (
            type(self.study_plan_repo) is StudyPlanRepository
            and hasattr(self.study_plan_repo, "session")
        ):
            sorted_items = sorted(
                created_items,
                key=lambda x: (x.scheduled_start, x.display_order),
            )
            return StudyPlanDTO(
                id=plan.id,
                user_id=plan.user_id,
                name=plan.name,
                description=plan.description,
                start_date=plan.start_date,
                end_date=plan.end_date,
                status=plan.status,
                generated_by_ai=plan.generated_by_ai,
                created_at=plan.created_at,
                updated_at=plan.updated_at,
                items=[StudyPlanItemDTO.from_orm(it) for it in sorted_items],
            )

        reloaded = await self.study_plan_repo.get_plan(user_id=user_id, plan_id=plan.id)
        if reloaded is None:
            raise StudyPlanNotFoundError("Failed to reload generated study plan.")
        dto = StudyPlanDTO.from_orm(reloaded)
        if created_items and not dto.items:
            dto.items = [StudyPlanItemDTO.model_validate(it) for it in created_items]
        return dto

    async def create_plan(
        self,
        user_id: uuid.UUID,
        name: str,
        start_date: date,
        end_date: date,
        description: str | None = None,
    ) -> StudyPlanDTO:
        """Create a study plan manually without AI."""
        if end_date < start_date:
            raise InvalidPlanDateError(
                f"end_date ({end_date}) cannot be earlier than start_date ({start_date})."
            )

        plan = await self.study_plan_repo.create_plan(
            user_id=user_id,
            name=name,
            start_date=start_date,
            end_date=end_date,
            description=description,
            generated_by_ai=False,
            status="draft",
        )

        if (
            type(self.study_plan_repo) is StudyPlanRepository
            and hasattr(self.study_plan_repo, "session")
        ):
            return StudyPlanDTO.from_orm(plan)

        reloaded = await self.study_plan_repo.get_plan(user_id=user_id, plan_id=plan.id)
        if reloaded is None:
            raise StudyPlanNotFoundError("Failed to load created study plan.")
        return StudyPlanDTO.from_orm(reloaded)

    async def get_plan(self, user_id: uuid.UUID, plan_id: uuid.UUID) -> StudyPlanDTO:
        """Retrieve a specific study plan and its items, enforcing tenant isolation."""
        plan = await self.study_plan_repo.get_plan(user_id=user_id, plan_id=plan_id)
        if plan is None:
            raise StudyPlanNotFoundError(f"Study plan {plan_id} not found.")
        return StudyPlanDTO.from_orm(plan)

    async def list_plans(
        self,
        user_id: uuid.UUID,
        skip: int = 0,
        limit: int = 50,
        status: str | None = None,
    ) -> tuple[list[StudyPlanDTO], int]:
        """List study plans for user with pagination and total count."""
        plans, total = await self.study_plan_repo.list_plans(
            user_id=user_id, skip=skip, limit=limit, status=status
        )
        return [StudyPlanDTO.from_orm(p) for p in plans], total

    async def delete_plan(self, user_id: uuid.UUID, plan_id: uuid.UUID) -> bool:
        """Delete a study plan, enforcing tenant isolation."""
        deleted = await self.study_plan_repo.delete_plan(user_id=user_id, plan_id=plan_id)
        if not deleted:
            raise StudyPlanNotFoundError(f"Study plan {plan_id} not found.")
        return True

    async def update_item_status(
        self,
        user_id: uuid.UUID,
        plan_id: uuid.UUID,
        item_id: uuid.UUID,
        status: str,
    ) -> StudyPlanItemDTO:
        """Update a study plan item's status, enforcing tenant isolation and check constraints."""
        valid_statuses = {"pending", "accepted", "in_progress", "completed", "dismissed"}
        clean_status = status.strip().lower()
        if clean_status not in valid_statuses:
            raise ValueError(
                f"Invalid status '{status}'. Must be one of: {', '.join(sorted(valid_statuses))}"
            )

        item = await self.study_plan_repo.update_item_status(
            user_id=user_id,
            plan_id=plan_id,
            item_id=item_id,
            status=clean_status,
        )
        if item is None:
            raise StudyPlanNotFoundError(f"Study plan item {item_id} not found.")
        return StudyPlanItemDTO.from_orm(item)

    async def accept_item(
        self, user_id: uuid.UUID, plan_id: uuid.UUID, item_id: uuid.UUID
    ) -> StudyPlanItemDTO:
        """Accept a study plan item, setting status='accepted' and accepted_at=now()."""
        now = datetime.now(UTC)
        item = await self.study_plan_repo.update_item_status(
            user_id=user_id,
            plan_id=plan_id,
            item_id=item_id,
            status="accepted",
            accepted_at=now,
        )
        if item is None:
            raise StudyPlanNotFoundError(f"Study plan item {item_id} not found.")
        return StudyPlanItemDTO.from_orm(item)

    async def dismiss_item(
        self, user_id: uuid.UUID, plan_id: uuid.UUID, item_id: uuid.UUID
    ) -> StudyPlanItemDTO:
        """Dismiss a study plan item, setting status='dismissed'."""
        item = await self.study_plan_repo.update_item_status(
            user_id=user_id,
            plan_id=plan_id,
            item_id=item_id,
            status="dismissed",
        )
        if item is None:
            raise StudyPlanNotFoundError(f"Study plan item {item_id} not found.")
        return StudyPlanItemDTO.from_orm(item)

    async def complete_item(
        self, user_id: uuid.UUID, plan_id: uuid.UUID, item_id: uuid.UUID
    ) -> StudyPlanItemDTO:
        """Complete a study plan item, setting status='completed', completed_at=now(), and accepted_at if not set."""
        now = datetime.now(UTC)
        item = await self.study_plan_repo.update_item_status(
            user_id=user_id,
            plan_id=plan_id,
            item_id=item_id,
            status="completed",
            completed_at=now,
        )
        if item is None:
            raise StudyPlanNotFoundError(f"Study plan item {item_id} not found.")
        return StudyPlanItemDTO.from_orm(item)

    async def bulk_action(
        self,
        user_id: uuid.UUID,
        plan_id: uuid.UUID,
        action: str,
        item_ids: list[uuid.UUID] | None = None,
    ) -> int:
        """Perform bulk accept or dismiss on pending items of a study plan."""
        clean_action = action.strip().lower()
        if clean_action not in ("accept", "dismiss"):
            raise ValueError(f"Invalid bulk action '{action}'. Must be 'accept' or 'dismiss'.")

        if isinstance(self.study_plan_repo, StudyPlanRepository):
            exists = await self.study_plan_repo.plan_exists(user_id=user_id, plan_id=plan_id)
        else:
            exists = (await self.study_plan_repo.get_plan(user_id=user_id, plan_id=plan_id)) is not None
        if not exists:
            raise StudyPlanNotFoundError(f"Study plan {plan_id} not found.")

        target_status = "accepted" if clean_action == "accept" else "dismissed"
        if (
            type(self.study_plan_repo) is StudyPlanRepository
            and hasattr(self.study_plan_repo, "session")
        ):
            return await self.study_plan_repo.bulk_update_status(
                user_id=user_id,
                plan_id=plan_id,
                target_status=target_status,
                item_ids=item_ids,
                _ownership_verified=True,
            )
        updated_count = await self.study_plan_repo.bulk_update_status(
            user_id=user_id,
            plan_id=plan_id,
            target_status=target_status,
            item_ids=item_ids,
        )
        return updated_count

    async def get_accepted_items_for_calendar(
        self,
        user_id: uuid.UUID,
        start_time: datetime,
        end_time: datetime,
    ) -> list[StudyPlanItemDTO]:
        """Fetch accepted, in-progress, and completed items for calendar aggregation within date range."""
        items = await self.study_plan_repo.list_accepted_items_in_range(
            user_id=user_id,
            range_start=start_time,
            range_end=end_time,
        )
        return [StudyPlanItemDTO.from_orm(item) for item in items]


def get_study_plan_service(
    study_plan_repo: Annotated[StudyPlanRepository, Depends(get_study_plan_repo)],
    calendar_service: Annotated[CalendarService, Depends(get_calendar_service)],
    gemini_adapter: Annotated[GeminiAdapter, Depends(get_gemini_adapter)],
    sanitizer: Annotated[PromptSanitizer, Depends(get_prompt_sanitizer)],
    quota_service: Annotated[AIQuotaService, Depends(get_quota_service)],
    usage_logger: Annotated[AIUsageLogger, Depends(get_ai_usage_logger)],
    job_repo: Annotated[JobRepository, Depends(get_job_repo)],
) -> StudyPlanService:
    """FastAPI dependency provider for StudyPlanService."""
    db_session = getattr(study_plan_repo, "session", None)
    return StudyPlanService(
        study_plan_repo=study_plan_repo,
        calendar_service=calendar_service,
        gemini_adapter=gemini_adapter,
        sanitizer=sanitizer,
        quota_service=quota_service,
        usage_logger=usage_logger,
        job_repo=job_repo,
        chapter_repo=ChapterRepository(db_session) if db_session is not None else None,
        practice_repo=PracticeRepository(db_session) if db_session is not None else None,
        summary_repo=SummaryRepository(db_session) if db_session is not None else None,
    )


__all__ = [
    "GeneratedPlanItem",
    "GeneratedPlanOutput",
    "InvalidPlanDateError",
    "QuotaExceededError",
    "QuotaServiceUnavailableError",
    "StudyPlanDTO",
    "StudyPlanItemDTO",
    "StudyPlanNotFoundError",
    "StudyPlanService",
    "StudyPlanServiceError",
    "get_study_plan_service",
]

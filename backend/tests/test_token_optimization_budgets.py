"""TDD tests for P0 token budget enforcement across all EduSense LLM flows."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.config import settings
from app.core.prompts import AI_OUTPUT_FORMAT_INSTRUCTIONS
from app.services.batch_summary_service import BatchSummaryService
from app.services.chapter_service import ChapterService, GeneratedChapterContent
from app.services.clo_service import CLOService, _ExtractedCLOResponse
from app.services.course_summary_service import CourseSummaryService, GeneratedCourseSummary
from app.services.grading_service import EssayGradingResult, GradingService
from app.services.question_generation_service import GeneratedQuestionSet, QuestionGenerationService
from app.services.sanitizer import PromptSanitizer
from app.services.token_budget_service import count_tokens, schema_prompt_tokens


def _make_chunks(n: int = 30, words_per_chunk: int = 180) -> list[SimpleNamespace]:
    base_sentence = (
        "Chủ nghĩa Mác Lênin giữ vai trò quyết định sự hình thành tư tưởng Hồ Chí Minh "
        "và là nền tảng kim chỉ nam cho mọi hành động cách mạng của Đảng. "
    )
    text = (base_sentence * max(1, words_per_chunk // 25)).strip()
    return [
        SimpleNamespace(
            id=uuid.uuid4(),
            chunk_index=i,
            page_number=i + 1,
            content=f"[Đoạn {i}] {text}",
            chapter_id=None,
        )
        for i in range(n)
    ]


def _make_clos(n: int = 15) -> list[dict[str, str]]:
    return [
        {
            "code": f"CLO{i + 1}",
            "description": (
                f"Phân tích và vận dụng kiến thức chuyên sâu về nội dung chuẩn đầu ra số {i + 1} "
                "trong thực tiễn nghiên cứu và học tập học phần đại học."
            ),
        }
        for i in range(n)
    ]


@pytest.mark.asyncio
async def test_chapter_summary_prompt_respects_max_input_tokens_and_drops_markdown_boilerplate() -> None:
    captured: dict[str, str] = {}

    async def fake_agenerate_structured(
        *, prompt: str, response_schema: type, system_instruction: str, **_: object
    ) -> GeneratedChapterContent:
        captured["prompt"] = prompt
        captured["system"] = system_instruction
        return GeneratedChapterContent(
            title="Chương 1",
            short_description="Tóm tắt ngắn.",
            detailed_summary="Nội dung từ tài liệu.",
            key_topics=["Chủ đề"],
            key_concepts=[],
        )

    adapter = SimpleNamespace(model="deepseek-flash", agenerate_structured=fake_agenerate_structured)
    svc = ChapterService(
        course_repo=SimpleNamespace(),
        chapter_repo=SimpleNamespace(save_summary_result=AsyncMock()),
        chunk_repo=SimpleNamespace(),
        gemini_adapter=adapter,
        usage_logger=SimpleNamespace(log_ai_call=AsyncMock()),
        sanitizer=PromptSanitizer(),
    )
    course = SimpleNamespace(id=uuid.uuid4(), name="Tư tưởng Hồ Chí Minh", syllabus_clos=_make_clos(18))
    chunks = _make_chunks(35)

    await svc._generate_chapter_summary(
        course=course,
        default_title="Chương 1",
        chunks=chunks,
        user_id=uuid.uuid4(),
        plan_code="pro",
    )

    total_tok = (
        count_tokens(captured["system"])
        + count_tokens(captured["prompt"])
        + schema_prompt_tokens(GeneratedChapterContent)
    )
    assert total_tok <= settings.max_input_tokens_summary
    assert AI_OUTPUT_FORMAT_INSTRUCTIONS not in captured["system"]


@pytest.mark.asyncio
async def test_course_summary_prompt_respects_max_input_tokens_and_drops_markdown_boilerplate() -> None:
    captured: dict[str, str] = {}

    async def fake_agenerate_structured(
        *, prompt: str, response_schema: type, system_instruction: str, **_: object
    ) -> GeneratedCourseSummary:
        captured["prompt"] = prompt
        captured["system"] = system_instruction
        return GeneratedCourseSummary(overview="Tổng quan môn học.", chapters=[], key_concepts=[])

    uid = uuid.uuid4()
    cid = uuid.uuid4()
    chunks = _make_chunks(40)
    doc = SimpleNamespace(
        id=uuid.uuid4(), title="POS361.docx", original_file_name="POS361.docx", status="embedded", created_at=0
    )
    course = SimpleNamespace(id=cid, user_id=uid, name="Tư tưởng Hồ Chí Minh", syllabus_clos=_make_clos(20))

    now_ts = datetime.now(timezone.utc)
    saved_dto = SimpleNamespace(
        id=uuid.uuid4(), course_id=cid, user_id=uid, overview="ok", chapters=[], key_concepts=[],
        source_document_ids=[], model_name="deepseek-flash", status="completed", is_edited=False,
        clo_ids=[], summary_scope_mode="document_outline", created_at=now_ts, updated_at=now_ts,
    )
    summary_repo = SimpleNamespace(
        get_by_course=AsyncMock(return_value=None),
        upsert_processing=AsyncMock(),
        upsert_summary=AsyncMock(return_value=saved_dto),
    )
    quota_cm = MagicMock()
    quota_cm.__aenter__ = AsyncMock(return_value=None)
    quota_cm.__aexit__ = AsyncMock(return_value=False)
    svc = CourseSummaryService(
        summary_repo=summary_repo,
        course_repo=SimpleNamespace(get_by_id=AsyncMock(return_value=course)),
        chapter_repo=SimpleNamespace(
            list_by_course=AsyncMock(
                return_value=[
                    SimpleNamespace(
                        id=uuid.uuid4(),
                        chapter_index=1,
                        title="C1",
                        detailed_summary="",
                        status="pending",
                        is_edited=False,
                    )
                ]
            ),
            get_by_course_and_index=AsyncMock(return_value=None),
            create_chapter=AsyncMock(),
        ),
        document_repo=SimpleNamespace(list_documents=AsyncMock(return_value=([doc], 1))),
        chunk_repo=SimpleNamespace(get_text_chunks_by_document=AsyncMock(return_value=chunks)),
        gemini_adapter=SimpleNamespace(model="deepseek-flash", agenerate_structured=fake_agenerate_structured),
        quota_service=SimpleNamespace(reserve=MagicMock(return_value=quota_cm)),
        usage_logger=SimpleNamespace(log_ai_call=AsyncMock()),
        sanitizer=PromptSanitizer(),
    )

    await svc._generate_locked(
        course=course,
        user_id=uid,
        plan_code="pro",
        clean_scope="document_outline",
        chapter_ids=None,
        existing_summary=None,
    )

    total_tok = (
        count_tokens(captured["system"])
        + count_tokens(captured["prompt"])
        + schema_prompt_tokens(GeneratedCourseSummary)
    )
    assert total_tok <= settings.max_input_tokens_summary
    assert AI_OUTPUT_FORMAT_INSTRUCTIONS not in captured["system"]


@pytest.mark.asyncio
async def test_batch_summary_reduce_enforces_max_input_tokens_summary() -> None:
    calls: list[tuple[str, str]] = []

    async def fake_agenerate_text(*, prompt: str, system_instruction: str, **_: object) -> SimpleNamespace:
        calls.append((system_instruction, prompt))
        long_partial = ("Nội dung tóm tắt chi tiết chương học phần quan trọng. " * 260).strip()
        return SimpleNamespace(text=long_partial, model="deepseek-flash")

    checkpoint_repo = SimpleNamespace(
        list_by_job=AsyncMock(return_value=[]),
        upsert_checkpoint=AsyncMock(),
    )
    svc = BatchSummaryService(
        checkpoint_repo=checkpoint_repo,
        gemini_adapter=SimpleNamespace(model="deepseek-flash", agenerate_text=fake_agenerate_text),
        sanitizer=PromptSanitizer(),
    )

    huge_texts = [("Đoạn kiến thức chuyên ngành đại học rất dài. " * 140).strip() for _ in range(12)]
    clo_ctx = "\n".join(f"- CLO{i}: Chuẩn đầu ra dài mô tả kỹ năng {i}" * 4 for i in range(15))

    await svc.summarize_in_batches(
        job_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        title="Giáo trình lớn",
        texts=huge_texts,
        clo_context=clo_ctx,
    )

    assert len(calls) >= 2
    for sys_inst, user_prompt in calls:
        assert count_tokens(sys_inst) + count_tokens(user_prompt) <= settings.max_input_tokens_summary


@pytest.mark.asyncio
async def test_question_gen_all_paths_respect_max_input_tokens_and_drop_markdown_boilerplate() -> None:
    captured_calls: list[tuple[str, str]] = []

    async def fake_agenerate_structured(
        *, prompt: str, response_schema: type, system_instruction: str, **_: object
    ) -> GeneratedQuestionSet:
        captured_calls.append((system_instruction, prompt))
        return GeneratedQuestionSet(
            bank_name="Ngân hàng ôn tập",
            description="Mô tả",
            questions=[
                {
                    "question_type": "multiple_choice",
                    "content": f"Câu hỏi duy nhất số {len(captured_calls)} kiểm tra nội dung Mác Lênin?",
                    "options": ["Đáp án A", "Đáp án B", "Đáp án C", "Đáp án D"],
                    "correct_answer": "Đáp án A",
                    "explanation": "Giải thích.",
                }
            ],
        )

    uid = uuid.uuid4()
    cid = uuid.uuid4()
    doc_id = uuid.uuid4()
    chunks = _make_chunks(35)
    course = SimpleNamespace(
        id=cid, user_id=uid, name="Tư tưởng Hồ Chí Minh", has_syllabus=True, syllabus_clos=_make_clos(20)
    )
    doc = SimpleNamespace(id=doc_id, user_id=uid, course_id=cid, original_file_name="TTHCM.docx", title="TTHCM.docx")

    now_ts = datetime.now(timezone.utc)
    created_bank = SimpleNamespace(
        id=uuid.uuid4(), user_id=uid, course_id=cid, document_id=doc_id, chapter_id=None,
        name="Bank", title="Bank", description="Desc", difficulty="medium",
        bank_type="document", source_type="custom", status="ACTIVE", question_count=1,
        preset_type=None, chapter_index=None, chapter_name=None,
        created_at=now_ts, updated_at=now_ts, questions=[],
    )
    q_repo = SimpleNamespace(
        session=None,
        list_existing_question_contents=AsyncMock(
            return_value=[(uuid.uuid4(), f"Câu hỏi cũ rất dài số {i} " * 8) for i in range(40)]
        ),
        get_recently_answered_question_ids=AsyncMock(return_value=[]),
        query_global_pool=AsyncMock(return_value=[]),
        get_random_questions_for_course=AsyncMock(return_value=[]),
        create_bank=AsyncMock(return_value=created_bank),
        create_question_bank=AsyncMock(return_value=created_bank),
        add_questions=AsyncMock(),
        add_questions_batch=AsyncMock(),
        get_bank=AsyncMock(return_value=created_bank),
        get_bank_with_questions=AsyncMock(return_value=created_bank),
        get_questions_by_bank=AsyncMock(return_value=[]),
        attach_questions_to_bank=AsyncMock(),
    )
    quota_cm = MagicMock()
    quota_cm.__aenter__ = AsyncMock(return_value=None)
    quota_cm.__aexit__ = AsyncMock(return_value=False)

    svc = QuestionGenerationService(
        question_repo=q_repo,
        document_repo=SimpleNamespace(
            get_by_id_and_user=AsyncMock(return_value=doc),
            list_by_course=AsyncMock(return_value=[doc]),
            list_documents=AsyncMock(return_value=([doc], 1)),
        ),
        chunk_repo=SimpleNamespace(get_text_chunks_by_document=AsyncMock(return_value=chunks)),
        course_repo=SimpleNamespace(
            get_by_id=AsyncMock(return_value=course),
            increment_question_generation_count=AsyncMock(return_value=1),
        ),
        chapter_repo=SimpleNamespace(list_by_course=AsyncMock(return_value=[])),
        gemini_adapter=SimpleNamespace(model="deepseek-flash", agenerate_structured=fake_agenerate_structured),
        quota_service=SimpleNamespace(reserve=MagicMock(return_value=quota_cm)),
        usage_logger=SimpleNamespace(log_ai_call=AsyncMock()),
        sanitizer=PromptSanitizer(),
    )

    # 1. generate_questions_from_document (previously uncapped!)
    await svc.generate_questions_from_document(user_id=uid, document_id=doc_id, num_questions=1)
    # 2. _regenerate_deficit_questions (previously uncapped!)
    await svc._regenerate_deficit_questions(
        user_id=uid,
        course_id=cid,
        course_name="Tư tưởng Hồ Chí Minh",
        deficit_counts={"multiple_choice": 1, "short_answer": 0, "essay": 0},
        difficulty="medium",
        sampled_chunks=[c.content for c in chunks[:15]],
        existing_questions=[],
        reused_pairs=[],
        single_chapter=None,
        chapter_by_index={},
        clo_context="\n".join(f"- CLO{i}: " + ("chuẩn đầu ra dài " * 20) for i in range(15)),
        db_avoid_contents=[f"Câu cũ rất dài {i} " * 8 for i in range(40)],
    )
    # 3. generate_custom_question_bank
    await svc.generate_custom_question_bank(
        user_id=uid,
        course_id=cid,
        num_multiple_choice=1,
        difficulty="medium",
    )
    # 4. generate_questions_for_course
    await svc.generate_questions_for_course(
        user_id=uid,
        course_id=cid,
        preset="midterm",
    )

    assert len(captured_calls) >= 4
    schema_tok = schema_prompt_tokens(GeneratedQuestionSet)
    for sys_inst, user_prompt in captured_calls:
        total_tok = count_tokens(sys_inst) + count_tokens(user_prompt) + schema_tok
        assert total_tok <= settings.max_input_tokens_question_gen
        assert AI_OUTPUT_FORMAT_INSTRUCTIONS not in sys_inst


@pytest.mark.asyncio
async def test_essay_grading_prompt_respects_max_input_tokens_grading_and_drops_markdown_boilerplate() -> None:
    captured: dict[str, str] = {}

    async def fake_agenerate_structured(
        *, prompt: str, response_schema: type, system_instruction: str, **_: object
    ) -> EssayGradingResult:
        captured["prompt"] = prompt
        captured["system"] = system_instruction
        return EssayGradingResult(
            score=8.0,
            max_score=10.0,
            rubric_breakdown=[
                {"criterion_name": "Nội dung chính xác", "awarded_points": 4.0, "max_points": 5.0, "comment": "Tốt"},
                {"criterion_name": "Phân tích", "awarded_points": 4.0, "max_points": 5.0, "comment": "Rõ"},
            ],
            feedback="Bài làm đạt yêu cầu.",
            rationale="Đầy đủ ý chính.",
        )

    uid = uuid.uuid4()
    cid = uuid.uuid4()
    big_chunks = _make_chunks(4, words_per_chunk=500)
    rag_chunks = [
        SimpleNamespace(
            chunk_id=ch.id,
            document_id=uuid.uuid4(),
            document_title="Giáo trình.pdf",
            chunk_index=i,
            page_number=i + 1,
            content=ch.content,
            similarity_score=0.90,
        )
        for i, ch in enumerate(big_chunks)
    ]
    retrieval_svc = SimpleNamespace(
        retrieve_context=AsyncMock(return_value=SimpleNamespace(chunks=rag_chunks))
    )
    quota_cm = MagicMock()
    quota_cm.__aenter__ = AsyncMock(return_value=None)
    quota_cm.__aexit__ = AsyncMock(return_value=False)

    svc = GradingService(
        practice_repo=SimpleNamespace(session=None),
        question_repo=SimpleNamespace(session=None),
        gemini_adapter=SimpleNamespace(model="deepseek-flash", agenerate_structured=fake_agenerate_structured),
        quota_service=SimpleNamespace(reserve=MagicMock(return_value=quota_cm)),
        usage_logger=SimpleNamespace(log_ai_call=AsyncMock()),
        sanitizer=PromptSanitizer(),
        retrieval_service=retrieval_svc,
    )
    q = SimpleNamespace(
        id=uuid.uuid4(),
        course_id=cid,
        question_type="essay",
        content="Phân tích tư tưởng Hồ Chí Minh về đại đoàn kết dân tộc?",
        correct_answer="Đáp án chuẩn rất chi tiết. " * 60,
        explanation="Giải thích barem. " * 40,
        rubric=[
            {"criterion_name": "Nội dung chính xác", "max_points": 5.0, "description": "Đúng luận điểm"},
            {"criterion_name": "Phân tích", "max_points": 5.0, "description": "Lập luận chặt chẽ"},
        ],
    )
    long_essay = "Bài làm chi tiết của học viên về đại đoàn kết dân tộc. " * 220

    await svc._evaluate_single_essay_question(
        user_id=uid,
        q=q,
        student_ans=long_essay,
        max_score_per_q=10.0,
        plan_code="pro",
    )

    total_tok = (
        count_tokens(captured["system"])
        + count_tokens(captured["prompt"])
        + schema_prompt_tokens(EssayGradingResult)
    )
    assert total_tok <= settings.max_input_tokens_grading
    assert AI_OUTPUT_FORMAT_INSTRUCTIONS not in captured["system"]


@pytest.mark.asyncio
async def test_clo_extract_respects_max_input_tokens_clo_extract() -> None:
    captured: dict[str, str] = {}

    async def fake_agenerate_structured(
        *, prompt: str, response_schema: type, system_instruction: str, **_: object
    ) -> _ExtractedCLOResponse:
        captured["prompt"] = prompt
        captured["system"] = system_instruction
        return _ExtractedCLOResponse(clos=[{"code": "CLO1", "description": "Hiểu khái niệm cơ bản."}])

    uid = uuid.uuid4()
    cid = uuid.uuid4()
    course = SimpleNamespace(id=cid, user_id=uid, name="Môn kỹ thuật")
    doc = SimpleNamespace(id=uuid.uuid4(), document_role="syllabus", status="embedded")
    chunks = _make_chunks(25, words_per_chunk=220)
    quota_cm = MagicMock()
    quota_cm.__aenter__ = AsyncMock(return_value=None)
    quota_cm.__aexit__ = AsyncMock(return_value=False)

    svc = CLOService(
        clo_repo=SimpleNamespace(
            sync_extracted_clos=AsyncMock(return_value=[]),
            upsert_bulk=AsyncMock(return_value=[]),
            list_by_course=AsyncMock(return_value=[]),
        ),
        course_repo=SimpleNamespace(
            get_by_id=AsyncMock(return_value=course),
            get_by_id_and_user=AsyncMock(return_value=course),
            update_syllabus_metadata=AsyncMock(),
            update=AsyncMock(),
        ),
        document_repo=SimpleNamespace(
            list_by_course=AsyncMock(return_value=[doc]),
            list_documents=AsyncMock(return_value=([doc], 1)),
        ),
        chunk_repo=SimpleNamespace(get_text_chunks_by_document=AsyncMock(return_value=chunks)),
        gemini_adapter=SimpleNamespace(model="deepseek-flash", agenerate_structured=fake_agenerate_structured),
        quota_service=SimpleNamespace(reserve=MagicMock(return_value=quota_cm)),
        usage_logger=SimpleNamespace(log_ai_call=AsyncMock()),
        sanitizer=PromptSanitizer(),
    )

    await svc.extract_clos_from_syllabus(user_id=uid, course_id=cid)

    total_tok = (
        count_tokens(captured["system"])
        + count_tokens(captured["prompt"])
        + schema_prompt_tokens(_ExtractedCLOResponse)
    )
    assert total_tok <= settings.max_input_tokens_clo_extract
    assert AI_OUTPUT_FORMAT_INSTRUCTIONS not in captured["system"]


@pytest.mark.asyncio
async def test_deepseek_agenerate_structured_invalid_json_does_not_record_usage() -> None:
    from unittest.mock import patch

    from pydantic import BaseModel

    from app.core.ai_types import consume_last_llm_usage, start_llm_usage_scope
    from app.providers.deepseek_adapter import DeepSeekAdapter

    class _MiniSchema(BaseModel):
        answer: str

    adapter = DeepSeekAdapter(api_key="test-key", model="deepseek-flash")
    bad_resp = MagicMock()
    bad_resp.status_code = 200
    bad_resp.json.return_value = {
        "model": "deepseek-flash",
        "choices": [{"message": {"content": '{"wrong_field": 123}'}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 1200, "completion_tokens": 50, "total_tokens": 1250},
    }
    good_resp = MagicMock()
    good_resp.status_code = 200
    good_resp.json.return_value = {
        "model": "deepseek-flash",
        "choices": [{"message": {"content": '{"answer": "ok"}'}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 800, "completion_tokens": 20, "total_tokens": 820},
    }

    with (
        start_llm_usage_scope(),
        patch("app.clients.redis_client.get_shared_http_client") as mock_get_client,
    ):
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(side_effect=[bad_resp, good_resp])
        mock_get_client.return_value = mock_client

        with pytest.raises(Exception):
            await adapter.agenerate_structured("prompt", _MiniSchema)
        assert consume_last_llm_usage() is None

        parsed = await adapter.agenerate_structured("prompt", _MiniSchema)
        assert parsed.answer == "ok"
        u = consume_last_llm_usage()
        assert u is not None
        assert u.prompt_tokens == 800


def test_gemini_parse_structured_response_invalid_json_does_not_record_usage() -> None:
    from pydantic import BaseModel

    from app.core.ai_types import consume_last_llm_usage, start_llm_usage_scope
    from app.providers.gemini_adapter import GeminiAdapter, GeminiAdapterError

    class _MiniSchema(BaseModel):
        answer: str

    adapter = GeminiAdapter(test_mode=True)
    fake_resp = SimpleNamespace(
        parsed=None,
        text='{"wrong": 1}',
        usage_metadata={"prompt_token_count": 950, "candidates_token_count": 30, "total_token_count": 980},
    )

    with start_llm_usage_scope():
        with pytest.raises(GeminiAdapterError):
            adapter._parse_structured_response(fake_resp, _MiniSchema, model_name="gemini-3-flash-preview")
        assert consume_last_llm_usage() is None


@pytest.mark.asyncio
async def test_grading_tier4_degraded_drains_leaked_usage_before_returning() -> None:
    from app.core.ai_types import consume_last_llm_usage, record_last_llm_usage, start_llm_usage_scope
    from app.core.errors import AllAIProvidersUnavailableError

    async def failing_with_leak(**_: object) -> EssayGradingResult:
        record_last_llm_usage(
            prompt_tokens=1500,
            completion_tokens=10,
            total_tokens=1510,
            model_name="deepseek-flash",
            provider_used="deepseek",
        )
        raise AllAIProvidersUnavailableError("all down")

    uid = uuid.uuid4()
    quota_cm = MagicMock()
    quota_cm.__aenter__ = AsyncMock(return_value=None)
    quota_cm.__aexit__ = AsyncMock(return_value=False)
    svc = GradingService(
        practice_repo=SimpleNamespace(session=None),
        question_repo=SimpleNamespace(session=None),
        gemini_adapter=SimpleNamespace(model="deepseek-flash", agenerate_structured=failing_with_leak),
        quota_service=SimpleNamespace(reserve=MagicMock(return_value=quota_cm)),
        usage_logger=SimpleNamespace(log_ai_call=AsyncMock()),
        sanitizer=PromptSanitizer(),
    )
    q = SimpleNamespace(
        id=uuid.uuid4(),
        course_id=None,
        question_type="essay",
        content="Câu hỏi?",
        correct_answer="Đáp án.",
        explanation="",
        rubric=[],
    )

    with start_llm_usage_scope():
        res = await svc._evaluate_single_essay_question(
            user_id=uid,
            q=q,
            student_ans="Trả lời thử.",
            max_score_per_q=10.0,
            plan_code="pro",
        )
        assert res["grading_tier"] == "tier4_degraded"
        assert consume_last_llm_usage() is None


def test_default_deepseek_model_is_deepseek_flash(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.ai_types import get_model_pricing
    from app.core.config import Settings

    monkeypatch.delenv("DEEPSEEK_MODEL", raising=False)
    fresh_settings = Settings(_env_file=None)
    assert fresh_settings.deepseek_model == "deepseek-flash"
    assert get_model_pricing("deepseek-flash", provider="deepseek").input_cost_per_million == 0.30


@pytest.mark.asyncio
async def test_syllabus_extraction_prompt_capped_at_4500_tokens_and_drops_markdown_boilerplate() -> None:
    from app.services.chapter_service import ExtractedSyllabusCLOs

    captured: dict[str, str] = {}

    async def fake_agenerate_structured(
        *, prompt: str, response_schema: type, system_instruction: str, **_: object
    ) -> ExtractedSyllabusCLOs:
        captured["prompt"] = prompt
        captured["system"] = system_instruction
        return ExtractedSyllabusCLOs(
            clos=[{"code": "CLO1", "description": "Trình bày được nội dung cơ bản của môn học."}],
            main_topics=["Chủ đề 1"],
        )

    uid = uuid.uuid4()
    cid = uuid.uuid4()
    did = uuid.uuid4()
    chunks = _make_chunks(30, words_per_chunk=350)
    course = SimpleNamespace(id=cid, user_id=uid, name="Tư tưởng Hồ Chí Minh", syllabus_clos=None)
    doc = SimpleNamespace(id=did, user_id=uid, course_id=cid, title="De_cuong.pdf")

    course_repo = SimpleNamespace(update_syllabus_metadata=AsyncMock())
    svc = ChapterService(
        course_repo=course_repo,
        chapter_repo=SimpleNamespace(),
        chunk_repo=SimpleNamespace(),
        gemini_adapter=SimpleNamespace(model="deepseek-flash", agenerate_structured=fake_agenerate_structured),
        sanitizer=PromptSanitizer(),
        usage_logger=SimpleNamespace(log_ai_call=AsyncMock()),
    )

    await svc._process_syllabus_document(course=course, document=doc, chunks=chunks)

    assert "prompt" in captured and "system" in captured
    assert AI_OUTPUT_FORMAT_INSTRUCTIONS not in captured["system"]
    total_tok = (
        count_tokens(captured["system"])
        + count_tokens(captured["prompt"])
        + schema_prompt_tokens(ExtractedSyllabusCLOs)
    )
    assert total_tok <= 4500


@pytest.mark.asyncio
async def test_syllabus_and_toc_usage_logged_without_deducting_daily_token_budget() -> None:
    from app.core.ai_types import record_last_llm_usage, start_llm_usage_scope
    from app.providers.usage_logger import AIUsageLogger
    from app.services.usage_service import AIUsageRecorder

    class _FakeRepo:
        def __init__(self) -> None:
            self.rows: list[dict[str, object]] = []

        async def create_log(self, **kwargs: object) -> SimpleNamespace:
            self.rows.append(kwargs)
            return SimpleNamespace(**kwargs)

    uid = uuid.uuid4()
    for logger_cls in (AIUsageLogger, AIUsageRecorder):
        repo = _FakeRepo()
        budget_svc = SimpleNamespace(
            record_daily_tokens=AsyncMock(),
            reconcile_actual_tokens=AsyncMock(),
        )
        svc = logger_cls(repository=repo, token_budget_service=budget_svc)

        with start_llm_usage_scope():
            for feat in ("syllabus_extraction", "chapter_toc_split"):
                record_last_llm_usage(
                    prompt_tokens=1800,
                    completion_tokens=200,
                    total_tokens=2000,
                    model_name="deepseek-flash",
                    provider_used="deepseek",
                )
                await svc.log_ai_call(user_id=uid, feature=feat, model_name="deepseek-flash")

            assert len(repo.rows) == 2
            assert all(r["total_tokens"] == 2000 for r in repo.rows)
            budget_svc.record_daily_tokens.assert_not_awaited()
            budget_svc.reconcile_actual_tokens.assert_not_awaited()

            # Normal interactive feature still deducts daily tokens
            record_last_llm_usage(
                prompt_tokens=900,
                completion_tokens=100,
                total_tokens=1000,
                model_name="deepseek-flash",
                provider_used="deepseek",
            )
            await svc.log_ai_call(user_id=uid, feature="chat", model_name="deepseek-flash")
            budget_svc.record_daily_tokens.assert_awaited_once_with(user_id=uid, tokens=1000)




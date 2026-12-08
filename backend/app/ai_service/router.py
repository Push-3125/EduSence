"""Internal API Layer for isolated EduSense AI Service (§4.3.1 / §4.4.2).

Exposes `/internal/v1/*` protected strictly by `X-Internal-Service-Token`, delegating
to `RequestRouter`, `QuotaManager`, and the separated `RAG` modules (`RetrievalModule`,
`PromptBuilder`, `GenerationModule`).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.ai_service.quota_router import (
    InternalChatRequest,
    InternalChunkPayload,
    InternalEmbedRequest,
    InternalGenerateQuestionsRequest,
    InternalGenerateRequest,
    InternalGradeRequest,
    InternalJevFilterRequest,
    InternalJevGradeRequest,
    InternalNotebookLMAddSourceRequest,
    InternalNotebookLMAskRequest,
    InternalNotebookLMCreateRequest,
    InternalNotebookLMDeleteNotebookRequest,
    InternalNotebookLMDeleteSourceRequest,
    InternalRAGAnswerRequest,
    InternalStudyPlanRequest,
    InternalSummarizeRequest,
    QuotaManager,
    RequestRouter,
    map_ai_exception,
)
from app.ai_service.security import verify_internal_service_token
from app.providers.embedding_adapter import get_embedding_adapter as get_embedding_adapter
from app.providers.gemini_adapter import get_gemini_adapter as get_gemini_adapter

router = APIRouter(
    prefix="/internal/v1",
    tags=["internal-ai"],
    dependencies=[Depends(verify_internal_service_token)],
)

_request_router = RequestRouter()


@router.post("/rag/answer")
async def internal_rag_answer(req: InternalRAGAnswerRequest) -> dict[str, Any]:
    """Full C4 Level 4 RAG endpoint (Quota -> Retrieval -> PromptBuilder -> Generation + Grounding)."""
    try:
        return await _request_router.handle_rag_answer(req)
    except Exception as exc:
        raise map_ai_exception(exc) from exc


@router.post("/chat")
async def internal_chat(req: InternalChatRequest) -> dict[str, Any]:
    try:
        return await _request_router.handle_chat(req)
    except Exception as exc:
        raise map_ai_exception(exc) from exc


@router.post("/generate")
async def internal_generate(req: InternalGenerateRequest) -> dict[str, Any]:
    try:
        return await _request_router.handle_generate(req)
    except Exception as exc:
        raise map_ai_exception(exc) from exc


@router.post("/embed")
async def internal_embed(req: InternalEmbedRequest) -> dict[str, Any]:
    try:
        return await _request_router.handle_embed(req)
    except Exception as exc:
        raise map_ai_exception(exc) from exc


@router.post("/summarize")
async def internal_summarize(req: InternalSummarizeRequest) -> dict[str, Any]:
    try:
        return await _request_router.handle_summarize(req)
    except Exception as exc:
        raise map_ai_exception(exc) from exc


@router.post("/generate-questions")
async def internal_generate_questions(req: InternalGenerateQuestionsRequest) -> dict[str, Any]:
    try:
        return await _request_router.handle_text_generation(
            user_id=req.user_id,
            plan_code=req.plan_code,
            prompt=req.prompt,
            system_instruction=req.system_instruction,
            feature=req.feature,
            max_output_tokens=req.max_output_tokens,
            enforce_quota=req.enforce_quota,
            log_usage=req.log_usage,
        )
    except Exception as exc:
        raise map_ai_exception(exc) from exc


@router.post("/study-plan")
async def internal_study_plan(req: InternalStudyPlanRequest) -> dict[str, Any]:
    try:
        return await _request_router.handle_text_generation(
            user_id=req.user_id,
            plan_code=req.plan_code,
            prompt=req.prompt,
            system_instruction=req.system_instruction,
            feature=req.feature,
            max_output_tokens=req.max_output_tokens,
            enforce_quota=req.enforce_quota,
            log_usage=req.log_usage,
        )
    except Exception as exc:
        raise map_ai_exception(exc) from exc


@router.post("/grade")
async def internal_grade(req: InternalGradeRequest) -> dict[str, Any]:
    try:
        return await _request_router.handle_grade(req)
    except Exception as exc:
        raise map_ai_exception(exc) from exc


@router.post("/jev/filter")
async def internal_jev_filter(req: InternalJevFilterRequest) -> dict[str, Any]:
    try:
        return await _request_router.handle_jev_filter(req)
    except Exception as exc:
        raise map_ai_exception(exc) from exc


@router.post("/jev/grade")
async def internal_jev_grade(req: InternalJevGradeRequest) -> dict[str, Any]:
    try:
        return await _request_router.handle_jev_grade(req)
    except Exception as exc:
        raise map_ai_exception(exc) from exc


@router.post("/notebooklm/ask")
async def internal_notebooklm_ask(req: InternalNotebookLMAskRequest) -> dict[str, Any]:
    try:
        return await _request_router.handle_notebooklm_ask(req)
    except Exception as exc:
        raise map_ai_exception(exc) from exc


@router.post("/notebooklm/create")
async def internal_notebooklm_create(req: InternalNotebookLMCreateRequest) -> dict[str, Any]:
    try:
        return await _request_router.handle_notebooklm_create(req)
    except Exception as exc:
        raise map_ai_exception(exc) from exc


@router.post("/notebooklm/add-source")
async def internal_notebooklm_add_source(
    req: InternalNotebookLMAddSourceRequest,
) -> dict[str, Any]:
    try:
        return await _request_router.handle_notebooklm_add_source(req)
    except Exception as exc:
        raise map_ai_exception(exc) from exc


@router.post("/notebooklm/delete-source")
async def internal_notebooklm_delete_source(
    req: InternalNotebookLMDeleteSourceRequest,
) -> dict[str, Any]:
    try:
        return await _request_router.handle_notebooklm_delete_source(req)
    except Exception as exc:
        raise map_ai_exception(exc) from exc


@router.post("/notebooklm/delete-notebook")
async def internal_notebooklm_delete_notebook(
    req: InternalNotebookLMDeleteNotebookRequest,
) -> dict[str, Any]:
    try:
        return await _request_router.handle_notebooklm_delete_notebook(req)
    except Exception as exc:
        raise map_ai_exception(exc) from exc


__all__ = [
    "InternalChatRequest",
    "InternalChunkPayload",
    "InternalEmbedRequest",
    "InternalGenerateQuestionsRequest",
    "InternalGenerateRequest",
    "InternalGradeRequest",
    "InternalJevFilterRequest",
    "InternalJevGradeRequest",
    "InternalNotebookLMAskRequest",
    "InternalRAGAnswerRequest",
    "InternalStudyPlanRequest",
    "InternalSummarizeRequest",
    "QuotaManager",
    "RequestRouter",
    "router",
]

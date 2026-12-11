"""QuotaManager & RequestRouter for isolated EduSense AI Service (C4 L3 Fig. 4/5 & L4 Fig. 12/13).

Enforces:
- Atomic Redis quota reservation before AI provider calls, automatic refund on failure,
  and fail-closed rejection (503) when Redis is unavailable (QA-04).
- At >= 80% usage, returns `quota_warning: true` in the response payload rather than
  writing to the notifications table directly (Architecture Design §4.3.1, p.26).
- Routes requests by AI task type: RAG/chat, text/structured/image generation, embedding,
  summarization (sync short vs async Redis queue for long docs), question generation,
  study planning, grading, Jev AI filtering/rubric grading, and NotebookLM fallback.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import uuid
from typing import Any, Literal

from fastapi import HTTPException, status
from pydantic import BaseModel, Field

from app.ai_service.rag import GenerationModule, PromptBuilder, RetrievalModule
from app.clients.queue_client import get_queue_client
from app.core.ai_types import (
    ChatMessage,
    ChatTurn,
    RetrievedChunk,
    RubricSpec,
    ai_usage_context,
    consume_last_llm_usage,
    start_llm_usage_scope,
)
from app.core.config import settings
from app.core.errors import (
    AllAIProvidersUnavailableError,
    GeminiCircuitOpenError,
    GeminiRateLimitError,
    GeminiTimeoutError,
)
from app.providers.jev_adapter import get_jev_adapter
from app.providers.notebooklm_provider import get_notebooklm_provider
from app.services.confidence_service import compute_rag_confidence
from app.services.grounding_checker import GroundingChecker
from app.services.quota_service import (
    AIQuotaService,
    QuotaExceededError,
    QuotaServiceUnavailableError,
    QuotaStatus,
    get_quota_service,
)
from app.services.semantic_grading_helper import evaluate_short_answer_tiers

logger = logging.getLogger("edusense.ai_service.quota_router")


# ---------------------------------------------------------------------------
# Internal Request Contracts
# ---------------------------------------------------------------------------


MAX_OCR_IMAGE_BYTES = 10 * 1024 * 1024
MAX_OCR_IMAGE_BASE64_CHARS = ((MAX_OCR_IMAGE_BYTES + 2) // 3) * 4 + 16


class InternalChunkPayload(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str = "Document"
    chunk_index: int = 0
    page_number: int | None = None
    content: str
    similarity_score: float = 0.0


class InternalChatTurnPayload(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class InternalRAGAnswerRequest(BaseModel):
    """Full C4 Level 4 RAG request: Quota -> Retrieval -> PromptBuilder -> Generation + Grounding."""

    user_id: uuid.UUID
    plan_code: str = "free"
    question: str = Field(..., min_length=1)
    document_scope: list[uuid.UUID] | None = None
    course_id: uuid.UUID | None = None
    history: list[InternalChatTurnPayload] = Field(default_factory=list)
    top_k: int = Field(default=5, ge=1, le=20)
    system_instruction: str | None = None
    temperature: float = 0.3
    max_output_tokens: int | None = None
    enforce_quota: bool = True
    log_usage: bool = True
    conversation_id: uuid.UUID | None = None


class InternalChatRequest(BaseModel):
    user_id: uuid.UUID
    plan_code: str = "free"
    prompt: str = Field(..., min_length=1)
    system_instruction: str | None = None
    history: list[dict[str, str]] = Field(default_factory=list)
    retrieved_chunks: list[InternalChunkPayload] = Field(default_factory=list)
    feature: str = "chat"
    run_grounding: bool = True
    temperature: float | None = None
    max_output_tokens: int | None = None
    enforce_quota: bool = True
    log_usage: bool = False


class InternalGenerateRequest(BaseModel):
    """Unified generation contract backing RemoteLLMAdapter in API Backend."""

    mode: Literal["text", "structured", "chat", "image_ocr"] = "text"
    user_id: uuid.UUID | None = None
    plan_code: str = "free"
    feature: str = "general"
    prompt: str = ""
    messages: list[dict[str, str]] = Field(default_factory=list)
    system_instruction: str | None = None
    temperature: float | None = None
    max_output_tokens: int | None = None
    json_schema: dict[str, Any] | None = None
    image_base64: str | None = None
    mime_type: str | None = None
    route_to_ollama: bool = False
    fallback_reason: str = "none"
    enforce_quota: bool = True
    log_usage: bool = False


class InternalEmbedRequest(BaseModel):
    texts: list[str] = Field(..., min_length=1)
    input_type: Literal["query", "passage"] = "passage"


class InternalSummarizeRequest(BaseModel):
    user_id: uuid.UUID
    plan_code: str = "free"
    prompt: str = Field(..., min_length=1)
    system_instruction: str | None = None
    feature: str = "summary"
    max_output_tokens: int | None = None
    document_id: uuid.UUID | None = None
    job_id: uuid.UUID | None = None
    summary_type: str = "comprehensive"
    allow_auto_async: bool = False
    enforce_quota: bool = True
    log_usage: bool = False


class InternalGenerateQuestionsRequest(BaseModel):
    user_id: uuid.UUID
    plan_code: str = "free"
    prompt: str = Field(..., min_length=1)
    system_instruction: str | None = None
    feature: str = "question_gen"
    max_output_tokens: int | None = None
    enforce_quota: bool = True
    log_usage: bool = False


class InternalStudyPlanRequest(BaseModel):
    user_id: uuid.UUID
    plan_code: str = "free"
    prompt: str = Field(..., min_length=1)
    system_instruction: str | None = None
    feature: str = "study_plan"
    max_output_tokens: int | None = None
    enforce_quota: bool = True
    log_usage: bool = False


class InternalGradeRequest(BaseModel):
    user_id: uuid.UUID
    plan_code: str = "free"
    question_type: Literal["short_answer", "essay"] = "essay"
    question_content: str = ""
    expected_answer: str = ""
    student_answer: str = ""
    prompt: str | None = None
    system_instruction: str | None = None
    max_score: float = 10.0
    max_output_tokens: int | None = None
    enforce_quota: bool = True
    log_usage: bool = False


class InternalJevFilterRequest(BaseModel):
    question: str = Field(..., min_length=1)
    reference_answer: str = ""
    chunks: list[InternalChunkPayload] = Field(default_factory=list)


class InternalJevGradeRequest(BaseModel):
    question: str
    reference_answer: str = ""
    contexts: list[str] = Field(default_factory=list)
    student_answer: str
    criteria: list[dict[str, Any]] = Field(default_factory=list)


class InternalNotebookLMAskRequest(BaseModel):
    notebook_id: str = Field(..., min_length=1)
    query: str = Field(..., min_length=1)
    history_context: str = ""


class InternalNotebookLMCreateRequest(BaseModel):
    title: str = Field(..., min_length=1)


class InternalNotebookLMAddSourceRequest(BaseModel):
    notebook_id: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    content: str = Field(..., min_length=1)


class InternalNotebookLMDeleteSourceRequest(BaseModel):
    notebook_id: str = Field(..., min_length=1)
    source_id: str = Field(..., min_length=1)


class InternalNotebookLMDeleteNotebookRequest(BaseModel):
    notebook_id: str = Field(..., min_length=1)


# ---------------------------------------------------------------------------
# QuotaManager (AI Service Component — Figure 4, 5, 12, 13)
# ---------------------------------------------------------------------------


class QuotaManager:
    """Checks, reserves, and refunds AI usage quota in Redis; emits quota_warning flag at 80%."""

    def __init__(self, quota_service: AIQuotaService | None = None) -> None:
        self._quota_service = quota_service

    def _service(self) -> AIQuotaService:
        return self._quota_service or get_quota_service()

    async def reserve(
        self,
        *,
        user_id: uuid.UUID,
        plan: str = "free",
        feature: str | None = None,
    ) -> QuotaStatus:
        """Atomically reserve 1 AI request in Redis; fail closed if Redis is down."""
        return await self._service().reserve_quota(
            user_id=user_id,
            plan_code=plan,
            feature=feature,
        )

    async def refund(
        self,
        *,
        user_id: uuid.UUID,
        feature: str | None = None,
    ) -> None:
        """Atomically refund 1 AI request in Redis when provider execution fails."""
        await self._service().refund_quota(user_id=user_id, feature=feature)


# ---------------------------------------------------------------------------
# Dynamic JSON-schema structured helper for RemoteLLMAdapter
# ---------------------------------------------------------------------------


def _resolve_gemini_adapter() -> Any:
    import app.ai_service.router as router_mod

    return router_mod.get_gemini_adapter()


def _resolve_embedding_adapter() -> Any:
    import app.ai_service.router as router_mod

    return router_mod.get_embedding_adapter()


def _build_dynamic_schema_instruction(
    system_instruction: str | None,
    json_schema: dict[str, Any] | None,
) -> str:
    schema_text = json.dumps(json_schema, ensure_ascii=False) if json_schema else "{}"
    directive = (
        "Return ONLY valid JSON matching the exact JSON Schema below (no markdown fences, "
        f"no commentary):\n{schema_text}"
    )
    if system_instruction and system_instruction.strip():
        return f"{system_instruction.strip()}\n\n{directive}"
    return directive


def _collect_llm_usage_payload(fallback_resp: Any) -> dict[str, Any]:
    """Drain any unconsumed LLMUsageAccumulator entries into internal HTTP response telemetry."""
    captured = consume_last_llm_usage()
    fallback_model = str(getattr(fallback_resp, "model", "") or "")
    fallback_provider = str(getattr(fallback_resp, "provider_used", "google") or "google")
    fallback_reason = str(getattr(fallback_resp, "fallback_reason", "none") or "none")
    fallback_p = int(getattr(fallback_resp, "prompt_tokens", 0) or 0)
    fallback_c = int(getattr(fallback_resp, "completion_tokens", 0) or 0)
    fallback_t = int(getattr(fallback_resp, "total_tokens", 0) or 0)
    fallback_hit = int(getattr(fallback_resp, "prompt_cache_hit_tokens", 0) or 0)
    fallback_miss = int(getattr(fallback_resp, "prompt_cache_miss_tokens", 0) or 0)

    if captured is not None and captured.total_tokens > 0:
        return {
            "model": captured.model_name or fallback_model,
            "provider_used": captured.provider_used or fallback_provider,
            "fallback_reason": captured.fallback_reason or fallback_reason,
            "prompt_tokens": captured.prompt_tokens,
            "completion_tokens": captured.completion_tokens,
            "total_tokens": captured.total_tokens,
            "prompt_cache_hit_tokens": captured.prompt_cache_hit_tokens,
            "prompt_cache_miss_tokens": captured.prompt_cache_miss_tokens,
            "usage_calls": [
                {
                    "prompt_tokens": e.prompt_tokens,
                    "completion_tokens": e.completion_tokens,
                    "total_tokens": e.total_tokens,
                    "prompt_cache_hit_tokens": e.prompt_cache_hit_tokens,
                    "prompt_cache_miss_tokens": e.prompt_cache_miss_tokens,
                    "model_name": e.model_name,
                    "provider_used": e.provider_used,
                    "fallback_reason": e.fallback_reason,
                }
                for e in captured.calls
            ],
        }

    return {
        "model": fallback_model,
        "provider_used": fallback_provider,
        "fallback_reason": fallback_reason,
        "prompt_tokens": fallback_p,
        "completion_tokens": fallback_c,
        "total_tokens": fallback_t,
        "prompt_cache_hit_tokens": fallback_hit,
        "prompt_cache_miss_tokens": fallback_miss,
    }


def _extract_json_dict(raw_text: str) -> dict[str, Any]:
    cleaned = (raw_text or "").strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    parsed = json.loads(cleaned)
    if isinstance(parsed, dict):
        return parsed
    return {"data": parsed}


# ---------------------------------------------------------------------------
# RequestRouter (AI Service Component — Figure 4, 5, 12, 13)
# ---------------------------------------------------------------------------


class RequestRouter:
    """Orchestrates internal AI requests across QuotaManager, RAG modules, and Providers."""

    def __init__(
        self,
        *,
        quota_manager: QuotaManager | None = None,
        retrieval_module: RetrievalModule | None = None,
        prompt_builder: PromptBuilder | None = None,
        generation_module: GenerationModule | None = None,
    ) -> None:
        self.quota_manager = quota_manager or QuotaManager()
        self.retrieval_module = retrieval_module or RetrievalModule()
        self.prompt_builder = prompt_builder or PromptBuilder()
        self.generation_module = generation_module or GenerationModule()

    async def handle_rag_answer(self, req: InternalRAGAnswerRequest) -> dict[str, Any]:
        """Execute full C4 Level 4 GenerationModule RAG sequence (Figure 12 & 13)."""
        quota_warning = False
        reserved = False
        if req.enforce_quota:
            q_status = await self.quota_manager.reserve(
                user_id=req.user_id,
                plan=req.plan_code,
                feature="chat",
            )
            reserved = True
            quota_warning = bool(q_status.is_warning)

        try:
            retrieval_res = await self.retrieval_module.retrieve_top_k(
                question=req.question,
                user_id=req.user_id,
                document_scope=req.document_scope,
                course_id=req.course_id,
                k=req.top_k,
            )
            history_turns = [
                ChatTurn(role=t.role, content=t.content) for t in req.history
            ]
            sys_prompt, user_prompt = self.prompt_builder.build(
                question=req.question,
                chunks=retrieval_res.chunks,
                history=history_turns,
                system_base=req.system_instruction,
            )

            with ai_usage_context(
                user_id=req.user_id,
                feature="chat",
                conversation_id=req.conversation_id,
                auto_persist=req.log_usage,
            ):
                answer_res = await self.generation_module.generate(
                    prompt=user_prompt,
                    chunks=retrieval_res.chunks,
                    system_instruction=sys_prompt,
                    temperature=req.temperature,
                    max_output_tokens=req.max_output_tokens,
                    quota_warning=quota_warning,
                    user_id=req.user_id,
                )
        except Exception:
            if reserved:
                await self.quota_manager.refund(user_id=req.user_id, feature="chat")
            raise

        usage_payload = _collect_llm_usage_payload(answer_res)
        return {
            "status": answer_res.status,
            "answer": answer_res.answer,
            "disclaimer": answer_res.disclaimer,
            "quota_warning": answer_res.quota_warning,
            "grounding_score": answer_res.grounding_score,
            "confidence_score": answer_res.confidence_score,
            "confidence_level": answer_res.confidence_level,
            **usage_payload,
            "sources": [
                {
                    "citation_order": src.citation_order,
                    "chunk_id": str(src.chunk_id),
                    "document_id": str(src.document_id),
                    "document_title": src.document_title,
                    "page_number": src.page_number,
                    "excerpt": src.excerpt,
                    "relevance_score": src.relevance_score,
                }
                for src in answer_res.sources
            ],
        }

    async def handle_chat(self, req: InternalChatRequest) -> dict[str, Any]:
        quota_warning = False
        reserved = False
        if req.enforce_quota:
            q_status = await self.quota_manager.reserve(
                user_id=req.user_id,
                plan=req.plan_code,
                feature=req.feature,
            )
            reserved = True
            quota_warning = bool(q_status.is_warning)

        try:
            adapter = _resolve_gemini_adapter()
            chunks = [
                RetrievedChunk(
                    chunk_id=c.chunk_id,
                    document_id=c.document_id,
                    document_title=c.document_title,
                    chunk_index=c.chunk_index,
                    page_number=c.page_number,
                    content=c.content,
                    similarity_score=c.similarity_score,
                )
                for c in req.retrieved_chunks
            ]

            with ai_usage_context(
                user_id=req.user_id,
                feature=req.feature,
                auto_persist=req.log_usage,
            ):
                llm_resp = await adapter.agenerate_text(
                    prompt=req.prompt,
                    system_instruction=req.system_instruction,
                    temperature=req.temperature if req.temperature is not None else 0.3,
                    max_output_tokens=req.max_output_tokens,
                )
        except Exception:
            if reserved:
                await self.quota_manager.refund(user_id=req.user_id, feature=req.feature)
            raise

        final_text = llm_resp.text
        grounding_data: dict[str, Any] = {
            "is_grounded": True,
            "grounding_score": 1.0,
            "citations": [],
            "unsupported_claims": [],
        }
        confidence_data: dict[str, Any] = {}

        if req.run_grounding:
            checker = GroundingChecker(embedding_adapter=_resolve_embedding_adapter())
            evaluation = await checker.verify_and_ground(
                generated_text=llm_resp.text,
                retrieved_chunks=chunks,
            )
            final_text = evaluation.final_text
            grounding_data = {
                "is_grounded": evaluation.is_grounded,
                "grounding_score": evaluation.grounding_score,
                "citations": [
                    {
                        "citation_order": vc.citation_order,
                        "chunk_id": str(vc.chunk_id),
                        "document_id": str(vc.document_id),
                        "document_title": vc.document_title,
                        "page_number": vc.page_number,
                        "quoted_text": vc.quoted_text,
                        "relevance_score": vc.relevance_score,
                    }
                    for vc in evaluation.verified_citations
                ],
                "unsupported_claims": evaluation.unsupported_claims,
            }
            if chunks:
                conf = compute_rag_confidence(
                    retrieval_score=max(c.similarity_score for c in chunks),
                    grounding_score=evaluation.grounding_score,
                    cited_count=len(evaluation.verified_citations),
                )
                confidence_data = {
                    "confidence_score": conf.score,
                    "confidence_level": conf.level,
                }

        usage_payload = _collect_llm_usage_payload(llm_resp)
        return {
            "answer": final_text,
            "quota_warning": quota_warning,
            **usage_payload,
            **grounding_data,
            **confidence_data,
        }

    async def handle_generate(self, req: InternalGenerateRequest) -> dict[str, Any]:
        """Handle unified LLM generation (text, structured JSON, multi-turn chat, image OCR)."""
        quota_warning = False
        reserved = False
        if req.enforce_quota and req.user_id is not None:
            q_status = await self.quota_manager.reserve(
                user_id=req.user_id,
                plan=req.plan_code,
                feature=req.feature,
            )
            reserved = True
            quota_warning = bool(q_status.is_warning)

        adapter = _resolve_gemini_adapter()
        try:
            with start_llm_usage_scope():
                if req.mode == "image_ocr":
                    if not req.image_base64 or not req.mime_type:
                        raise HTTPException(
                            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="image_base64 and mime_type are required for image_ocr mode.",
                        )
                    if len(req.image_base64) > MAX_OCR_IMAGE_BASE64_CHARS:
                        raise HTTPException(
                            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            detail="Image payload exceeds maximum allowed size (10 MB).",
                        )
                    raw_bytes = base64.b64decode(req.image_base64)
                    if len(raw_bytes) > MAX_OCR_IMAGE_BYTES:
                        raise HTTPException(
                            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            detail="Decoded image exceeds maximum allowed size (10 MB).",
                        )
                    extracted = await adapter.aextract_text_from_image(
                        image_bytes=raw_bytes,
                        mime_type=req.mime_type,
                        prompt=req.prompt or None,
                    )
                    return {
                        "text": extracted,
                        "model": adapter.model,
                        "provider_used": "google",
                        "fallback_reason": "none",
                        "prompt_tokens": 0,
                        "completion_tokens": 0,
                        "total_tokens": 0,
                        "quota_warning": quota_warning,
                    }

                if req.mode == "chat":
                    chat_msgs = [
                        ChatMessage(role=m.get("role", "user"), content=m.get("content", ""))
                        for m in req.messages
                    ]
                    llm_resp = await adapter.agenerate_chat(
                        messages=chat_msgs,
                        system_instruction=req.system_instruction,
                        temperature=req.temperature if req.temperature is not None else 0.7,
                        route_to_ollama=req.route_to_ollama,
                        fallback_reason=req.fallback_reason,
                    )
                    return {
                        "text": llm_resp.text,
                        **_collect_llm_usage_payload(llm_resp),
                        "finish_reason": llm_resp.finish_reason,
                        "quota_warning": quota_warning,
                    }

                if req.mode == "structured":
                    sys_inst = _build_dynamic_schema_instruction(
                        req.system_instruction, req.json_schema
                    )
                    llm_resp = await adapter.agenerate_text(
                        prompt=req.prompt,
                        system_instruction=sys_inst,
                        temperature=req.temperature if req.temperature is not None else 0.2,
                        max_output_tokens=req.max_output_tokens,
                        route_to_ollama=req.route_to_ollama,
                        fallback_reason=req.fallback_reason,
                    )
                    parsed_json = _extract_json_dict(llm_resp.text)
                    return {
                        "parsed": parsed_json,
                        "text": llm_resp.text,
                        **_collect_llm_usage_payload(llm_resp),
                        "quota_warning": quota_warning,
                    }

                # Default: mode == "text"
                llm_resp = await adapter.agenerate_text(
                    prompt=req.prompt,
                    system_instruction=req.system_instruction,
                    temperature=req.temperature if req.temperature is not None else 0.7,
                    max_output_tokens=req.max_output_tokens,
                    route_to_ollama=req.route_to_ollama,
                    fallback_reason=req.fallback_reason,
                )
                return {
                    "text": llm_resp.text,
                    **_collect_llm_usage_payload(llm_resp),
                    "finish_reason": llm_resp.finish_reason,
                    "quota_warning": quota_warning,
                }
        except Exception:
            if reserved and req.user_id is not None:
                await self.quota_manager.refund(user_id=req.user_id, feature=req.feature)
            raise

    async def handle_embed(self, req: InternalEmbedRequest) -> dict[str, Any]:
        adapter = _resolve_embedding_adapter()
        if req.input_type == "query":
            vectors = await adapter.aembed_batch(req.texts, input_type="query")
        else:
            vectors = await adapter.aembed_passages(req.texts)
        return {
            "embeddings": vectors,
            "model": adapter.model,
            "dimension": adapter.dimension,
            "count": len(vectors),
        }

    async def handle_summarize(self, req: InternalSummarizeRequest) -> dict[str, Any]:
        """Short docs: sync summarization; long docs above threshold: enqueue after quota check."""
        quota_warning = False
        reserved = False
        if req.enforce_quota:
            q_status = await self.quota_manager.reserve(
                user_id=req.user_id,
                plan=req.plan_code,
                feature=req.feature,
            )
            reserved = True
            quota_warning = bool(q_status.is_warning)

        threshold = int(getattr(settings, "auto_async_char_threshold", 15000))
        if req.allow_auto_async and req.document_id is not None and len(req.prompt) > threshold:
            qc = get_queue_client()
            task_id = await asyncio.to_thread(
                qc.dispatch_task,
                "app.worker.tasks.summary.generate_summary",
                kwargs={
                    "job_id": str(req.job_id or uuid.uuid4()),
                    "user_id": str(req.user_id),
                    "document_id": str(req.document_id),
                    "summary_type": req.summary_type,
                    "plan_code": req.plan_code,
                },
                queue="summaries",
            )
            return {
                "status": "queued",
                "task_id": task_id,
                "quota_warning": quota_warning,
            }

        try:
            with ai_usage_context(
                user_id=req.user_id,
                feature=req.feature,
                auto_persist=req.log_usage,
            ):
                res = await self.handle_text_generation(
                    user_id=req.user_id,
                    plan_code=req.plan_code,
                    prompt=req.prompt,
                    system_instruction=req.system_instruction,
                    feature=req.feature,
                    max_output_tokens=req.max_output_tokens,
                )
            res["quota_warning"] = quota_warning
            return res
        except Exception:
            if reserved:
                await self.quota_manager.refund(user_id=req.user_id, feature=req.feature)
            raise

    async def handle_text_generation(
        self,
        *,
        user_id: uuid.UUID,
        plan_code: str,
        prompt: str,
        system_instruction: str | None,
        feature: str,
        max_output_tokens: int | None,
        enforce_quota: bool = False,
        log_usage: bool = False,
    ) -> dict[str, Any]:
        quota_warning = False
        reserved = False
        if enforce_quota:
            q_status = await self.quota_manager.reserve(
                user_id=user_id,
                plan=plan_code,
                feature=feature,
            )
            reserved = True
            quota_warning = bool(q_status.is_warning)

        try:
            adapter = _resolve_gemini_adapter()
            with ai_usage_context(
                user_id=user_id,
                feature=feature,
                auto_persist=log_usage,
            ):
                llm_resp = await adapter.agenerate_text(
                    prompt=prompt,
                    system_instruction=system_instruction,
                    max_output_tokens=max_output_tokens,
                )
        except Exception:
            if reserved:
                await self.quota_manager.refund(user_id=user_id, feature=feature)
            raise

        return {
            "text": llm_resp.text,
            "quota_warning": quota_warning,
            **_collect_llm_usage_payload(llm_resp),
        }

    async def handle_grade(self, req: InternalGradeRequest) -> dict[str, Any]:
        if req.question_type == "short_answer" and req.expected_answer and not req.prompt:
            tier_result = await evaluate_short_answer_tiers(
                student_ans=req.student_answer,
                reference_ans=req.expected_answer,
                accepted_synonyms=None,
                max_score=req.max_score,
                embedding_adapter=_resolve_embedding_adapter(),
            )
            return {
                "tier_decision": tier_result.tier,
                "score": tier_result.awarded_score,
                "similarity": tier_result.semantic_similarity,
                "needs_llm": tier_result.tier == "tier3_llm_needed",
                "feedback": tier_result.feedback or tier_result.reason,
            }

        if not req.prompt:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Grading prompt is required for LLM rubric evaluation.",
            )
        return await self.handle_text_generation(
            user_id=req.user_id,
            plan_code=req.plan_code,
            prompt=req.prompt,
            system_instruction=req.system_instruction,
            feature="grading",
            max_output_tokens=req.max_output_tokens,
            enforce_quota=req.enforce_quota,
            log_usage=req.log_usage,
        )

    async def handle_jev_filter(self, req: InternalJevFilterRequest) -> dict[str, Any]:
        adapter = get_jev_adapter()
        chunks = [
            RetrievedChunk(
                chunk_id=c.chunk_id,
                document_id=c.document_id,
                document_title=c.document_title,
                chunk_index=c.chunk_index,
                page_number=c.page_number,
                content=c.content,
                similarity_score=c.similarity_score,
            )
            for c in req.chunks
        ]
        filtered = await adapter.filter_relevant_chunks(
            question=req.question,
            reference_answer=req.reference_answer,
            chunks=chunks,
        )
        return {
            "chunks": [
                {
                    "chunk_id": str(c.chunk_id),
                    "document_id": str(c.document_id),
                    "document_title": c.document_title,
                    "chunk_index": c.chunk_index,
                    "page_number": c.page_number,
                    "content": c.content,
                    "similarity_score": c.similarity_score,
                }
                for c in filtered
            ]
        }

    async def handle_jev_grade(self, req: InternalJevGradeRequest) -> dict[str, Any]:
        adapter = get_jev_adapter()
        criteria_specs = [RubricSpec.model_validate(item) for item in req.criteria]
        result = await adapter.grade_rubric(
            question=req.question,
            reference_answer=req.reference_answer,
            contexts=req.contexts,
            student_answer=req.student_answer,
            criteria=criteria_specs,
        )
        return result.model_dump()

    async def handle_notebooklm_ask(self, req: InternalNotebookLMAskRequest) -> dict[str, Any]:
        provider = get_notebooklm_provider()
        res = await provider.ask(
            notebook_id=req.notebook_id,
            query=req.query,
            history_context=req.history_context,
        )
        return {
            "text": res.text,
            "notebook_id": res.notebook_id,
            "references": res.references,
        }

    async def handle_notebooklm_create(
        self, req: InternalNotebookLMCreateRequest
    ) -> dict[str, Any]:
        provider = get_notebooklm_provider()
        notebook_id = await provider.create_notebook(req.title)
        return {"notebook_id": notebook_id}

    async def handle_notebooklm_add_source(
        self, req: InternalNotebookLMAddSourceRequest
    ) -> dict[str, Any]:
        provider = get_notebooklm_provider()
        source_id = await provider.add_text_source(
            notebook_id=req.notebook_id,
            title=req.title,
            content=req.content,
        )
        return {"source_id": source_id}

    async def handle_notebooklm_delete_source(
        self, req: InternalNotebookLMDeleteSourceRequest
    ) -> dict[str, Any]:
        provider = get_notebooklm_provider()
        await provider.delete_source(notebook_id=req.notebook_id, source_id=req.source_id)
        return {"deleted": True}

    async def handle_notebooklm_delete_notebook(
        self, req: InternalNotebookLMDeleteNotebookRequest
    ) -> dict[str, Any]:
        provider = get_notebooklm_provider()
        await provider.delete_notebook(notebook_id=req.notebook_id)
        return {"deleted": True}


def map_ai_exception(exc: Exception) -> HTTPException:
    """Translate AI Service domain/quota/provider exceptions to standardized HTTP statuses."""
    if isinstance(exc, HTTPException):
        return exc
    if isinstance(exc, (GeminiRateLimitError, QuotaExceededError)):
        return HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc))
    if isinstance(exc, GeminiTimeoutError):
        return HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail=str(exc))
    if isinstance(
        exc,
        (GeminiCircuitOpenError, AllAIProvidersUnavailableError, QuotaServiceUnavailableError),
    ):
        return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    logger.exception("Unhandled AI Service error: %s", exc)
    return HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail="AI Service failed to process request.",
    )


__all__ = [
    "InternalChatRequest",
    "InternalChatTurnPayload",
    "InternalChunkPayload",
    "InternalEmbedRequest",
    "InternalGenerateQuestionsRequest",
    "InternalGenerateRequest",
    "InternalGradeRequest",
    "InternalJevFilterRequest",
    "InternalJevGradeRequest",
    "InternalNotebookLMAddSourceRequest",
    "InternalNotebookLMAskRequest",
    "InternalNotebookLMCreateRequest",
    "InternalNotebookLMDeleteNotebookRequest",
    "InternalNotebookLMDeleteSourceRequest",
    "InternalRAGAnswerRequest",
    "InternalStudyPlanRequest",
    "InternalSummarizeRequest",
    "QuotaManager",
    "RequestRouter",
    "map_ai_exception",
]

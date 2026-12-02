"""RequestRouter for isolated EduSense AI Service internal endpoints (§4.3.1 / §4.4.2).

Centralizes all LLM generation, Dense Embedding, GroundingChecker, ConfidenceService,
and Semantic Grading operations behind `/internal/v1/*` protected by
`X-Internal-Service-Token`.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.ai_service.security import verify_internal_service_token
from app.core.errors import (
    AllAIProvidersUnavailableError,
    GeminiCircuitOpenError,
    GeminiRateLimitError,
    GeminiTimeoutError,
)
from app.providers.embedding_adapter import get_embedding_adapter
from app.providers.gemini_adapter import get_gemini_adapter
from app.services.confidence_service import compute_rag_confidence
from app.services.grounding_checker import GroundingChecker
from app.services.retrieval_service import RetrievedChunk
from app.services.semantic_grading_helper import evaluate_short_answer_tiers

logger = logging.getLogger("edusense.ai_service.router")

router = APIRouter(
    prefix="/internal/v1",
    tags=["internal-ai"],
    dependencies=[Depends(verify_internal_service_token)],
)


# ---------------------------------------------------------------------------
# Internal Request / Response Contracts
# ---------------------------------------------------------------------------


class InternalChunkPayload(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str = "Document"
    chunk_index: int = 0
    page_number: int | None = None
    content: str
    similarity_score: float = 0.0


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


class InternalGenerateQuestionsRequest(BaseModel):
    user_id: uuid.UUID
    plan_code: str = "free"
    prompt: str = Field(..., min_length=1)
    system_instruction: str | None = None
    feature: str = "question_gen"
    max_output_tokens: int | None = None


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


class RequestRouter:
    """Orchestrates internal AI requests across FailoverOrchestrator, Embedding, and Grounding."""

    async def handle_chat(self, req: InternalChatRequest) -> dict[str, Any]:
        adapter = get_gemini_adapter()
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

        llm_resp = await adapter.agenerate_text(
            prompt=req.prompt,
            system_instruction=req.system_instruction,
            temperature=req.temperature if req.temperature is not None else 0.3,
            max_output_tokens=req.max_output_tokens,
        )

        final_text = llm_resp.text
        grounding_data: dict[str, Any] = {
            "is_grounded": True,
            "grounding_score": 1.0,
            "citations": [],
            "unsupported_claims": [],
        }
        confidence_data: dict[str, Any] = {}

        if req.run_grounding:
            # Preserves EduSense's Two-tier Grounding (soft warning when score < 0.5, fallback on empty chunks)
            checker = GroundingChecker()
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

        return {
            "answer": final_text,
            "model": llm_resp.model,
            "provider_used": llm_resp.provider_used,
            "fallback_reason": llm_resp.fallback_reason,
            "prompt_tokens": llm_resp.prompt_tokens,
            "completion_tokens": llm_resp.completion_tokens,
            "total_tokens": llm_resp.total_tokens,
            **grounding_data,
            **confidence_data,
        }

    async def handle_embed(self, req: InternalEmbedRequest) -> dict[str, Any]:
        adapter = get_embedding_adapter()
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

    async def handle_text_generation(
        self,
        *,
        user_id: uuid.UUID,
        plan_code: str,
        prompt: str,
        system_instruction: str | None,
        feature: str,
        max_output_tokens: int | None,
    ) -> dict[str, Any]:
        _ = (user_id, plan_code, feature)
        adapter = get_gemini_adapter()
        llm_resp = await adapter.agenerate_text(
            prompt=prompt,
            system_instruction=system_instruction,
            max_output_tokens=max_output_tokens,
        )
        return {
            "text": llm_resp.text,
            "model": llm_resp.model,
            "provider_used": llm_resp.provider_used,
            "fallback_reason": llm_resp.fallback_reason,
            "prompt_tokens": llm_resp.prompt_tokens,
            "completion_tokens": llm_resp.completion_tokens,
            "total_tokens": llm_resp.total_tokens,
        }

    async def handle_grade(self, req: InternalGradeRequest) -> dict[str, Any]:
        if req.question_type == "short_answer" and req.expected_answer and not req.prompt:
            tier_result = await evaluate_short_answer_tiers(
                student_ans=req.student_answer,
                reference_ans=req.expected_answer,
                accepted_synonyms=None,
                max_score=req.max_score,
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
        )


_request_router = RequestRouter()


def _map_ai_exception(exc: Exception) -> HTTPException:
    if isinstance(exc, HTTPException):
        return exc
    if isinstance(exc, GeminiRateLimitError):
        return HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc))
    if isinstance(exc, GeminiTimeoutError):
        return HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail=str(exc))
    if isinstance(exc, (GeminiCircuitOpenError, AllAIProvidersUnavailableError)):
        return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    logger.exception("Unhandled AI Service error: %s", exc)
    return HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail="AI Service failed to process request.",
    )


@router.post("/chat")
async def internal_chat(req: InternalChatRequest) -> dict[str, Any]:
    try:
        return await _request_router.handle_chat(req)
    except Exception as exc:
        raise _map_ai_exception(exc) from exc


@router.post("/embed")
async def internal_embed(req: InternalEmbedRequest) -> dict[str, Any]:
    try:
        return await _request_router.handle_embed(req)
    except Exception as exc:
        raise _map_ai_exception(exc) from exc


@router.post("/summarize")
async def internal_summarize(req: InternalSummarizeRequest) -> dict[str, Any]:
    try:
        return await _request_router.handle_text_generation(
            user_id=req.user_id,
            plan_code=req.plan_code,
            prompt=req.prompt,
            system_instruction=req.system_instruction,
            feature=req.feature,
            max_output_tokens=req.max_output_tokens,
        )
    except Exception as exc:
        raise _map_ai_exception(exc) from exc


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
        )
    except Exception as exc:
        raise _map_ai_exception(exc) from exc


@router.post("/grade")
async def internal_grade(req: InternalGradeRequest) -> dict[str, Any]:
    try:
        return await _request_router.handle_grade(req)
    except Exception as exc:
        raise _map_ai_exception(exc) from exc


__all__ = ["RequestRouter", "router"]

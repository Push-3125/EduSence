"""Parameterized RAG retrieval and end-to-end evaluation harness for EduSense.

Reads an external JSON evaluation dataset (never stored inside the repository),
measures Hybrid Vector + Lexical retrieval latency, recall@K, and optionally
runs full PrimaryRAGProvider generation via the configured internal AI service.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import sys
import time
import uuid
from pathlib import Path
from typing import Any

# Allow direct execution from repository root or backend/
_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.clients.ai_client import close_ai_client, get_ai_client, get_embedding_client, get_llm_client  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.core.database import async_session_factory, engine  # noqa: E402
from app.repositories.chunk_repo import DocumentChunkRepository  # noqa: E402
from app.services.chat_orchestrator import PrimaryRAGProvider  # noqa: E402
from app.services.chat_service import ChatService  # noqa: E402
from app.services.confidence_service import evaluate_rag_retrieval_gate  # noqa: E402
from app.services.retrieval_service import RetrievalService  # noqa: E402
from app.services.sanitizer import PromptSanitizer  # noqa: E402


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate EduSense RAG retrieval quality and latency.")
    parser.add_argument("--dataset", required=True, help="Path to external JSON dataset file.")
    parser.add_argument("--user-id", required=True, help="Owner user UUID for tenant-scoped retrieval.")
    parser.add_argument("--course-id", required=True, help="Target course UUID.")
    parser.add_argument("--document-id", default=None, help="Optional document UUID filter.")
    parser.add_argument("--output", required=True, help="Path to write raw JSON evaluation report.")
    parser.add_argument("--top-k", type=int, default=5, help="Top-K chunks per retrieval call (default: 5).")
    parser.add_argument("--min-similarity", type=float, default=0.5, help="Minimum vector similarity (default: 0.5).")
    parser.add_argument("--run-llm", action="store_true", help="Also run PrimaryRAGProvider LLM generation.")
    parser.add_argument("--delay-seconds", type=float, default=0.8, help="Delay between LLM calls (default: 0.8s).")
    parser.add_argument("--warmup", type=int, default=1, help="Number of unmeasured warmup retrievals (default: 1).")
    return parser.parse_args()


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    idx = min(len(sorted_vals) - 1, max(0, int(round((pct / 100.0) * (len(sorted_vals) - 1)))))
    return sorted_vals[idx]


async def run_evaluation(args: argparse.Namespace) -> dict[str, Any]:
    with open(args.dataset, encoding="utf-8") as f:
        dataset = json.load(f)

    items: list[dict[str, Any]] = dataset.get("items", [])
    user_id = uuid.UUID(args.user_id)
    course_id = uuid.UUID(args.course_id)
    doc_ids = [uuid.UUID(args.document_id)] if args.document_id else None

    sanitizer = PromptSanitizer()
    ai_client = get_ai_client()
    embedding_adapter = get_embedding_client(ai_client)
    llm_adapter = get_llm_client(ai_client) if args.run_llm else None

    results: list[dict[str, Any]] = []
    try:
        async with async_session_factory() as session:
            chunk_repo = DocumentChunkRepository(session)
            retrieval_service = RetrievalService(
                chunk_repo=chunk_repo,
                embedding_adapter=embedding_adapter,
            )
            rag_provider = (
                PrimaryRAGProvider(
                    retrieval_service=retrieval_service,
                    gemini_adapter=llm_adapter,
                    sanitizer=sanitizer,
                    default_system_instruction=ChatService.RAG_SYSTEM_INSTRUCTION,
                )
                if llm_adapter is not None
                else None
            )

            # Warm-up embedding client, HTTP connection pool, and Postgres HNSW cache
            for _ in range(max(0, int(args.warmup))):
                if items:
                    await retrieval_service.retrieve_context(
                        user_id=user_id,
                        query=str(items[0]["query"]),
                        document_ids=doc_ids,
                        course_id=course_id,
                        top_k=args.top_k,
                        min_similarity=args.min_similarity,
                    )

            for idx, item in enumerate(items, start=1):
                query = str(item["query"])
                expected = [int(x) for x in item.get("expected_chunk_indices", [])]
                scope = str(item.get("scope", "in_scope"))

                assessment = sanitizer.assess_prompt_injection(query)
                sanitized_query = assessment.sanitized_text or query

                t0 = time.perf_counter()
                ret_res = await retrieval_service.retrieve_context(
                    user_id=user_id,
                    query=sanitized_query,
                    document_ids=doc_ids,
                    course_id=course_id,
                    top_k=args.top_k,
                    min_similarity=args.min_similarity,
                )
                retrieval_ms = (time.perf_counter() - t0) * 1000.0

                top_indices = [int(c.chunk_index) for c in ret_res.chunks]
                top_scores = [round(float(c.similarity_score), 4) for c in ret_res.chunks]
                gate_pre, score_pre = evaluate_rag_retrieval_gate(ret_res.chunks)

                recall_hit: bool | None = None
                if scope == "in_scope" and expected:
                    recall_hit = any(ci in top_indices for ci in expected)

                row: dict[str, Any] = {
                    "id": item.get("id", f"Q{idx:02d}"),
                    "chapter": item.get("chapter", ""),
                    "scope": scope,
                    "summary": item.get("summary", ""),
                    "expected_chunk_indices": expected,
                    "retrieved_chunk_indices": top_indices,
                    "retrieved_scores": top_scores,
                    "recall_at_5": recall_hit,
                    "retrieval_ms": round(retrieval_ms, 2),
                    "pre_gate": gate_pre,
                    "pre_retrieval_score": round(float(score_pre), 4),
                    "gate_decision": gate_pre,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                    "llm_latency_ms": 0.0,
                    "model_name": None,
                    "answer": "",
                }

                if rag_provider is not None:
                    t_llm = time.perf_counter()
                    reply = await rag_provider.generate_reply(
                        user_id=user_id,
                        course_id=course_id,
                        query=query,
                        history=[],
                        document_ids=doc_ids,
                        system_instruction=ChatService.RAG_SYSTEM_INSTRUCTION,
                        pre_retrieved=(ret_res.has_relevant_context, list(ret_res.chunks)),
                        pre_gate_result=(gate_pre, score_pre),
                    )
                    llm_ms = (time.perf_counter() - t_llm) * 1000.0
                    row["gate_decision"] = reply.gate_decision
                    row["prompt_tokens"] = int(reply.prompt_tokens)
                    row["completion_tokens"] = int(reply.completion_tokens)
                    row["total_tokens"] = int(reply.total_tokens)
                    row["llm_latency_ms"] = round(llm_ms, 2)
                    row["model_name"] = reply.model_name
                    row["answer"] = reply.raw_text

                    if args.delay_seconds > 0 and idx < len(items):
                        await asyncio.sleep(args.delay_seconds)

                results.append(row)
                print(
                    f"[{idx:02d}/{len(items)}] {row['id']:5s} scope={scope:12s} "
                    f"ret_ms={row['retrieval_ms']:6.1f} top5={top_indices} "
                    f"recall@5={recall_hit} gate={row['gate_decision']:7s} "
                    f"ptok={row['prompt_tokens']}"
                )
    finally:
        await close_ai_client()
        await engine.dispose()

    in_scope_rows = [r for r in results if r["scope"] == "in_scope"]
    oos_rows = [r for r in results if r["scope"] != "in_scope"]
    latencies = sorted(float(r["retrieval_ms"]) for r in results)
    prompt_toks = [int(r["prompt_tokens"]) for r in results if int(r["prompt_tokens"]) > 0]
    recall_hits = sum(1 for r in in_scope_rows if r["recall_at_5"] is True)
    in_abstain = sum(1 for r in in_scope_rows if r["gate_decision"] == "abstain")
    oos_abstain = sum(1 for r in oos_rows if r["gate_decision"] == "abstain")

    summary = {
        "config": {
            "hybrid_bm25_enabled": bool(settings.hybrid_bm25_enabled),
            "rag_vector_candidate_limit": int(getattr(settings, "rag_vector_candidate_limit", 30)),
            "rag_lexical_candidate_limit": int(getattr(settings, "rag_lexical_candidate_limit", 60)),
            "max_input_tokens_chat": int(settings.max_input_tokens_chat),
            "embedding_model": settings.embedding_model,
            "top_k": args.top_k,
        },
        "total_items": len(results),
        "in_scope_count": len(in_scope_rows),
        "oos_count": len(oos_rows),
        "recall_at_5_hits": recall_hits,
        "recall_at_5_rate": round(recall_hits / len(in_scope_rows), 4) if in_scope_rows else 0.0,
        "in_scope_abstain_count": in_abstain,
        "oos_abstain_count": oos_abstain,
        "avg_prompt_tokens": round(statistics.mean(prompt_toks), 1) if prompt_toks else 0.0,
        "retrieval_ms_min": round(min(latencies), 2) if latencies else 0.0,
        "retrieval_ms_median": round(statistics.median(latencies), 2) if latencies else 0.0,
        "retrieval_ms_p95": round(_percentile(latencies, 95), 2) if latencies else 0.0,
        "retrieval_ms_max": round(max(latencies), 2) if latencies else 0.0,
    }
    payload = {"summary": summary, "results": results}

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print("\nSUMMARY:", json.dumps(summary, ensure_ascii=False, indent=2))
    return payload


def main() -> None:
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    args = _parse_args()
    asyncio.run(run_evaluation(args))


if __name__ == "__main__":
    main()

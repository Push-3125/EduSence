"""Shared Dense Embedding Adapter for EduSense (YC 6 & 7 / Invariant 4).

Single shared Dense Embedding layer powering:
- RAG Retrieval (`RetrievalService`)
- Semantic Grounding Verification (`GroundingChecker`)
- 3-Tier Semantic Grading (`GradingService`)
- Question Deduplication (`QuestionGenerationService`)
- Batch Summary Post-processing Deduplication (`SummaryService`)

Supports:
- `local_dense` (default): `fastembed` ONNX runtime with `intfloat/multilingual-e5-small` (384d)
  or `BAAI/bge-m3` (1024d), configured via `EMBEDDING_PROVIDER`, `EMBEDDING_MODEL`,
  and `EMBEDDING_DIMENSION`.
- `gemini`: Google Gemini Embedding via `google-genai` SDK.
- Automatic E5 prefixing (`"query: "` / `"passage: "`) when using E5 family models.
- Thread-safe lazy loading (`threading.Lock`) + `asyncio.to_thread` non-blocking inference.
- Startup fail-fast dimension verification against PostgreSQL pgvector columns & model dim.
"""

from __future__ import annotations

import asyncio
import hashlib
import inspect
import logging
import math
import os
import re
import threading
import time
import unicodedata
from functools import lru_cache
from typing import Any, Literal

from google import genai
from google.genai import types
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import settings

logger = logging.getLogger("edusense.providers.embedding")

DEFAULT_EMBED_BATCH_SIZE: int = 100
EmbeddingInputType = Literal["query", "passage"]

# Known curated multilingual model dimensions for startup fail-fast validation before download
_KNOWN_LOCAL_MODEL_DIMS: dict[str, int] = {
    "intfloat/multilingual-e5-small": 384,
    "intfloat/multilingual-e5-base": 768,
    "intfloat/multilingual-e5-large": 1024,
    "BAAI/bge-m3": 1024,
}


# ---------------------------------------------------------------------------
# Domain Exceptions
# ---------------------------------------------------------------------------


class EmbeddingAdapterError(Exception):
    """Base exception for all embedding adapter errors."""


class EmbeddingConfigurationError(EmbeddingAdapterError):
    """Raised when the embedding provider is misconfigured."""


class EmbeddingProviderError(EmbeddingAdapterError):
    """Raised when generating embeddings fails."""


# ---------------------------------------------------------------------------
# Vector Math Utilities
# ---------------------------------------------------------------------------


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Compute cosine similarity between two equal-length float vectors in [-1.0, 1.0]."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for a, b in zip(vec_a, vec_b, strict=False):
        dot += a * b
        norm_a += a * a
        norm_b += b * b
    if norm_a <= 0.0 or norm_b <= 0.0:
        return 0.0
    sim = dot / (math.sqrt(norm_a) * math.sqrt(norm_b))
    return round(max(-1.0, min(1.0, float(sim))), 6)


def _normalize_for_local_fallback(text_val: str) -> str:
    """Normalize text for deterministic offline test-mode vector projection."""
    cleaned = unicodedata.normalize("NFC", text_val or "").lower().strip()
    cleaned = re.sub(r"^(?:query|passage):\s*", "", cleaned)
    cleaned = re.sub(r"[^\w\s]", " ", cleaned, flags=re.UNICODE)
    return re.sub(r"\s+", " ", cleaned).strip()


def _resolve_expected_model_dimension(provider: str, model_name: str) -> int | None:
    """Return known output dimension for a local dense model, or None if unknown."""
    if provider != "local_dense":
        return None
    if model_name in _KNOWN_LOCAL_MODEL_DIMS:
        return _KNOWN_LOCAL_MODEL_DIMS[model_name]
    try:
        from fastembed import TextEmbedding

        for entry in TextEmbedding.list_supported_models():
            if entry.get("model") == model_name and entry.get("dim"):
                return int(entry["dim"])
    except Exception:
        return None
    return None


# ---------------------------------------------------------------------------
# Startup Fail-Fast pgvector Dimension Check
# ---------------------------------------------------------------------------


async def verify_db_vector_dimension(
    engine: AsyncEngine,
    expected_dimension: int | None = None,
) -> None:
    """Verify configured EMBEDDING_DIMENSION matches both the local model and PostgreSQL pgvector columns.

    Raises RuntimeError (fail-fast) on any dimension mismatch.
    """
    target_dim = int(expected_dimension or settings.embedding_dimension)

    # 1. Verify configured model's actual output dimension matches target_dim
    model_dim = _resolve_expected_model_dimension(
        settings.embedding_provider.strip().lower(),
        settings.embedding_model,
    )
    if model_dim is not None and model_dim != target_dim:
        raise RuntimeError(
            f"CRITICAL STARTUP ERROR: Model dimension mismatch for '{settings.embedding_model}': "
            f"model outputs {model_dim}d but EMBEDDING_DIMENSION={target_dim}."
        )

    # 2. Verify PostgreSQL pgvector column dimensions match target_dim
    query = text(
        """
        SELECT c.relname AS table_name,
               a.attname AS column_name,
               format_type(a.atttypid, a.atttypmod) AS col_type
        FROM pg_attribute a
        JOIN pg_class c ON c.oid = a.attrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND ((c.relname = 'document_chunks' AND a.attname = 'embedding')
               OR (c.relname = 'questions' AND a.attname = 'question_embedding'))
          AND a.attnum > 0
          AND NOT a.attisdropped
        """
    )
    async with engine.connect() as conn:
        rows = (await conn.execute(query)).fetchall()

    for table_name, column_name, col_type in rows:
        match = re.search(r"vector\((\d+)\)", str(col_type))
        if not match:
            continue
        db_dim = int(match.group(1))
        if db_dim != target_dim:
            raise RuntimeError(
                f"CRITICAL STARTUP ERROR: Embedding dimension mismatch on {table_name}.{column_name}: "
                f"DB has vector({db_dim}) but EMBEDDING_DIMENSION={target_dim} "
                f"(model={settings.embedding_model}). Run Alembic migration and re-embed first."
            )

    logger.info(
        "Verified embedding dimensions match EMBEDDING_DIMENSION=%d (provider=%s, model=%s).",
        target_dim,
        settings.embedding_provider,
        settings.embedding_model,
    )


# ---------------------------------------------------------------------------
# Shared Dense Embedding Adapter
# ---------------------------------------------------------------------------


class EmbeddingAdapter:
    """Unified Dense Embedding adapter supporting local ONNX (fastembed) and Gemini."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        dimension: int | None = None,
        provider: str | None = None,
        client: Any = None,
        local_model: Any = None,
        test_mode: bool = False,
        batch_size: int = DEFAULT_EMBED_BATCH_SIZE,
    ) -> None:
        self.provider: str = (
            provider
            or ("gemini" if client is not None else settings.embedding_provider)
            or "local_dense"
        ).strip().lower()
        self.model: str = (
            model
            or (
                settings.gemini_embedding_model
                if self.provider == "gemini"
                else settings.embedding_model
            )
            or "intfloat/multilingual-e5-small"
        )
        self.dimension: int = int(dimension or settings.embedding_dimension or 384)
        self.batch_size: int = max(1, batch_size)
        self.test_mode: bool = test_mode
        self._local_model: Any = local_model
        self._client: Any = client
        self._load_lock = threading.Lock()

        if self._client is not None:
            self.provider = "gemini"
        elif self._local_model is not None:
            self.provider = "local_dense"
        elif self.test_mode:
            logger.info(
                "EmbeddingAdapter running in test mode (provider=%s, model=%s, dim=%d).",
                self.provider,
                self.model,
                self.dimension,
            )
        elif self.provider == "gemini":
            resolved_api_key = api_key or settings.gemini_api_key
            if not resolved_api_key:
                raise EmbeddingConfigurationError(
                    "Gemini API key is not configured for EMBEDDING_PROVIDER=gemini."
                )
            self._client = genai.Client(api_key=resolved_api_key)
        else:
            self.provider = "local_dense"

    def _requires_e5_prefix(self) -> bool:
        """Return True when the configured dense model belongs to the E5 family."""
        return "e5" in self.model.lower()

    def format_text_for_embedding(
        self,
        text_val: str,
        input_type: EmbeddingInputType = "passage",
    ) -> str:
        """Apply mandatory E5 prefix ('query: ' / 'passage: ') when using E5 models."""
        cleaned = (text_val or "").strip()
        if not self._requires_e5_prefix():
            return cleaned
        lowered = cleaned.lower()
        if lowered.startswith(("query:", "passage:")):
            return cleaned
        prefix = "query: " if input_type == "query" else "passage: "
        return f"{prefix}{cleaned}"

    def _get_or_load_local_model(self) -> Any:
        """Lazily initialize fastembed ONNX TextEmbedding model with double-checked lock."""
        if self._local_model is not None:
            return self._local_model
        with self._load_lock:
            if self._local_model is not None:
                return self._local_model
            try:
                from fastembed import TextEmbedding
                from fastembed.common.model_description import ModelSource, PoolingType

                cache_dir = settings.fastembed_cache_path or "/app/.fastembed_cache"
                os.makedirs(cache_dir, exist_ok=True)

                supported_names = {
                    m.get("model") for m in TextEmbedding.list_supported_models()
                }
                if self.model not in supported_names:
                    if self.model == "intfloat/multilingual-e5-small":
                        TextEmbedding.add_custom_model(
                            model="intfloat/multilingual-e5-small",
                            pooling=PoolingType.MEAN,
                            normalization=True,
                            sources=ModelSource(hf="intfloat/multilingual-e5-small"),
                            dim=384,
                            model_file="onnx/model.onnx",
                            description=(
                                "Multilingual E5 Small (384d, 512 tokens, 100 languages incl. Vietnamese)"
                            ),
                        )
                    elif self.model == "BAAI/bge-m3":
                        TextEmbedding.add_custom_model(
                            model="BAAI/bge-m3",
                            pooling=PoolingType.CLS,
                            normalization=True,
                            sources=ModelSource(hf="BAAI/bge-m3"),
                            dim=1024,
                            model_file="onnx/model.onnx",
                            description="BGE-M3 Multilingual Dense Embedding (1024d)",
                        )

                logger.info(
                    "Loading local dense embedding model '%s' (dim=%d, cache_dir=%s)...",
                    self.model,
                    self.dimension,
                    cache_dir,
                )
                self._local_model = TextEmbedding(
                    model_name=self.model,
                    cache_dir=cache_dir,
                )
                return self._local_model
            except Exception as exc:
                logger.error("Failed to load local dense embedding model '%s': %s", self.model, exc)
                raise EmbeddingProviderError(
                    f"Failed to load local dense embedding model '{self.model}': {exc}"
                ) from exc

    def _mock_embed(self, text_val: str) -> list[float]:
        """Generate deterministic, token-hashed unit-normalized vector for test mode."""
        normalized = _normalize_for_local_fallback(text_val)
        tokens = normalized.split() if normalized else ["_empty_"]
        vec = [0.0] * self.dimension
        for tok in tokens:
            digest = hashlib.sha256(tok.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % self.dimension
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign
            # Add character 3-grams so morphological variants share partial cosine overlap
            if len(tok) >= 3:
                for i in range(len(tok) - 2):
                    ng_digest = hashlib.sha256(tok[i : i + 3].encode("utf-8")).digest()
                    ng_idx = int.from_bytes(ng_digest[:4], "big") % self.dimension
                    ng_sign = 1.0 if (ng_digest[4] & 1) == 0 else -1.0
                    vec[ng_idx] += 0.35 * ng_sign
        norm = math.sqrt(sum(x * x for x in vec))
        if norm > 0.0:
            return [round(x / norm, 6) for x in vec]
        return [0.0] * self.dimension

    def _embed_local_sync(self, formatted_texts: list[str]) -> list[list[float]]:
        """Execute synchronous local ONNX dense embedding with dimension validation."""
        model = self._get_or_load_local_model()
        try:
            raw_vectors = list(model.embed(formatted_texts, batch_size=min(32, self.batch_size)))
        except Exception as exc:
            logger.error("Local dense embedding failed: %s", exc)
            raise EmbeddingProviderError(f"Local dense embedding failed: {exc}") from exc

        vectors: list[list[float]] = []
        for idx, raw_vec in enumerate(raw_vectors):
            vec = [float(v) for v in (raw_vec.tolist() if hasattr(raw_vec, "tolist") else raw_vec)]
            if len(vec) != self.dimension:
                raise EmbeddingProviderError(
                    f"Local dense embedding vector at index {idx} has dimension {len(vec)}, "
                    f"expected {self.dimension} (model={self.model})."
                )
            vectors.append(vec)
        return vectors

    def _extract_embeddings(self, response: Any) -> list[list[float]]:
        """Extract float vector lists from Gemini API response object or test double."""
        vectors: list[list[float]] = []

        if hasattr(response, "embeddings") and response.embeddings is not None:
            for item in response.embeddings:
                if hasattr(item, "values"):
                    vectors.append([float(v) for v in item.values])
                elif isinstance(item, dict) and "values" in item:
                    vectors.append([float(v) for v in item["values"]])
                elif isinstance(item, (list, tuple)):
                    vectors.append([float(v) for v in item])
        elif hasattr(response, "embedding") and response.embedding is not None:
            item = response.embedding
            if hasattr(item, "values"):
                vectors.append([float(v) for v in item.values])
            elif isinstance(item, dict) and "values" in item:
                vectors.append([float(v) for v in item["values"]])
            elif isinstance(item, (list, tuple)):
                vectors.append([float(v) for v in item])
        elif isinstance(response, dict):
            if "embeddings" in response and isinstance(response["embeddings"], list):
                for item in response["embeddings"]:
                    if isinstance(item, dict) and "values" in item:
                        vectors.append([float(v) for v in item["values"]])
                    elif hasattr(item, "values"):
                        vectors.append([float(v) for v in item.values])
                    elif isinstance(item, (list, tuple)):
                        vectors.append([float(v) for v in item])
            elif "embedding" in response:
                item = response["embedding"]
                if isinstance(item, dict) and "values" in item:
                    vectors.append([float(v) for v in item["values"]])
                elif isinstance(item, (list, tuple)):
                    vectors.append([float(v) for v in item])
        elif isinstance(response, (list, tuple)):
            if response and isinstance(response[0], (list, tuple)):
                vectors = [[float(v) for v in inner] for inner in response]
            elif response and isinstance(response[0], (int, float)):
                vectors = [[float(v) for v in response]]

        if not vectors:
            raise EmbeddingProviderError(
                f"Could not extract embeddings from Gemini API response: {response}"
            )

        for idx, vec in enumerate(vectors):
            if len(vec) != self.dimension:
                raise EmbeddingProviderError(
                    f"Embedding vector at index {idx} has dimension {len(vec)}, expected {self.dimension}."
                )

        return vectors

    def embed_batch(
        self,
        texts: list[str],
        *,
        input_type: EmbeddingInputType = "passage",
    ) -> list[list[float]]:
        """Generate dense vector embeddings for a list of texts synchronously."""
        if not texts:
            return []

        formatted = [self.format_text_for_embedding(t, input_type=input_type) for t in texts]

        if self.test_mode and self._client is None and self._local_model is None:
            return [self._mock_embed(t) for t in formatted]

        if self.provider == "local_dense":
            return self._embed_local_sync(formatted)

        all_vectors: list[list[float]] = []
        for i in range(0, len(formatted), self.batch_size):
            batch = formatted[i : i + self.batch_size]
            contents_payload = [
                types.Content(parts=[types.Part.from_text(text=t)])
                for t in batch
            ]
            max_retries = 5
            attempt = 0
            while True:
                attempt += 1
                try:
                    config = (
                        types.EmbedContentConfig(output_dimensionality=self.dimension)
                        if self.dimension
                        else None
                    )
                    response = self._client.models.embed_content(
                        model=self.model,
                        contents=contents_payload,
                        config=config,
                    )
                    all_vectors.extend(self._extract_embeddings(response))
                    break
                except EmbeddingAdapterError:
                    raise
                except Exception as exc:
                    err_str = str(exc)
                    is_rate_limit = (
                        "429" in err_str
                        or "RESOURCE_EXHAUSTED" in err_str
                        or "quota" in err_str.lower()
                    )
                    if is_rate_limit and attempt <= max_retries:
                        match = re.search(r"retry in ([\d\.]+)s", err_str, re.IGNORECASE)
                        wait_seconds = (
                            float(match.group(1)) + 2.0
                            if match
                            else min(65.0, 15.0 * (2 ** (attempt - 1)))
                        )
                        if "PYTEST_CURRENT_TEST" in os.environ:
                            wait_seconds = 0.01
                        time.sleep(wait_seconds)
                        continue
                    logger.error("Sync embedding generation failed for batch %d: %s", i, exc)
                    raise EmbeddingProviderError(f"Embedding call failed: {exc}") from exc

            if i + self.batch_size < len(formatted) and "PYTEST_CURRENT_TEST" not in os.environ:
                time.sleep(0.1)

        return all_vectors

    def embed_text(
        self,
        text: str,
        *,
        input_type: EmbeddingInputType = "passage",
    ) -> list[float]:
        """Generate a dense vector embedding for a single text string synchronously."""
        vectors = self.embed_batch([text], input_type=input_type)
        if not vectors:
            raise EmbeddingProviderError("Embedding provider returned empty vector.")
        return vectors[0]

    async def aembed_batch(
        self,
        texts: list[str],
        *,
        input_type: EmbeddingInputType = "passage",
    ) -> list[list[float]]:
        """Generate dense vector embeddings for a list of texts asynchronously."""
        if not texts:
            return []

        formatted = [self.format_text_for_embedding(t, input_type=input_type) for t in texts]

        if self.test_mode and self._client is None and self._local_model is None:
            return [self._mock_embed(t) for t in formatted]

        if self.provider == "local_dense":
            return await asyncio.to_thread(self._embed_local_sync, formatted)

        all_vectors: list[list[float]] = []
        for i in range(0, len(formatted), self.batch_size):
            batch = formatted[i : i + self.batch_size]
            contents_payload = [
                types.Content(parts=[types.Part.from_text(text=t)])
                for t in batch
            ]
            max_retries = 5
            attempt = 0
            while True:
                attempt += 1
                try:
                    config = (
                        types.EmbedContentConfig(output_dimensionality=self.dimension)
                        if self.dimension
                        else None
                    )
                    if hasattr(self._client, "aio") and hasattr(self._client.aio, "models"):
                        res = self._client.aio.models.embed_content(
                            model=self.model,
                            contents=contents_payload,
                            config=config,
                        )
                        response = await res if inspect.isawaitable(res) else res
                    else:
                        res = self._client.models.embed_content(
                            model=self.model,
                            contents=contents_payload,
                            config=config,
                        )
                        response = await res if inspect.isawaitable(res) else res

                    all_vectors.extend(self._extract_embeddings(response))
                    break
                except EmbeddingAdapterError:
                    raise
                except Exception as exc:
                    err_str = str(exc)
                    is_rate_limit = (
                        "429" in err_str
                        or "RESOURCE_EXHAUSTED" in err_str
                        or "quota" in err_str.lower()
                    )
                    if is_rate_limit and attempt <= max_retries:
                        match = re.search(r"retry in ([\d\.]+)s", err_str, re.IGNORECASE)
                        wait_seconds = (
                            float(match.group(1)) + 2.0
                            if match
                            else min(65.0, 15.0 * (2 ** (attempt - 1)))
                        )
                        if "PYTEST_CURRENT_TEST" in os.environ:
                            wait_seconds = 0.01
                        await asyncio.sleep(wait_seconds)
                        continue
                    logger.error("Async embedding generation failed for batch %d: %s", i, exc)
                    raise EmbeddingProviderError(f"Async embedding call failed: {exc}") from exc

            if i + self.batch_size < len(formatted) and "PYTEST_CURRENT_TEST" not in os.environ:
                await asyncio.sleep(0.1)

        return all_vectors

    async def aembed_text(
        self,
        text: str,
        *,
        input_type: EmbeddingInputType = "passage",
    ) -> list[float]:
        """Generate a single dense vector embedding asynchronously."""
        vectors = await self.aembed_batch([text], input_type=input_type)
        if not vectors:
            raise EmbeddingProviderError("Embedding provider returned empty vector.")
        return vectors[0]

    async def aembed_query(self, query: str) -> list[float]:
        """Generate a query-prefixed dense vector asynchronously."""
        return await self.aembed_text(query, input_type="query")

    async def aembed_passages(self, passages: list[str]) -> list[list[float]]:
        """Generate passage-prefixed dense vectors asynchronously."""
        return await self.aembed_batch(passages, input_type="passage")

    async def acompute_similarity(self, text_a: str, text_b: str) -> float:
        """Compute Dense Embedding cosine similarity between two texts asynchronously."""
        if not (text_a or "").strip() or not (text_b or "").strip():
            return 0.0
        vectors = await self.aembed_passages([text_a, text_b])
        if len(vectors) < 2:
            return 0.0
        return max(0.0, cosine_similarity(vectors[0], vectors[1]))


@lru_cache
def get_embedding_adapter() -> EmbeddingAdapter:
    """FastAPI and dependency injection provider returning cached EmbeddingAdapter instance."""
    is_test = settings.app_env == "test" or "PYTEST_CURRENT_TEST" in os.environ
    use_test_mode = is_test or (
        settings.embedding_provider.strip().lower() == "gemini"
        and settings.debug
        and not settings.gemini_api_key
    )
    return EmbeddingAdapter(
        provider=settings.embedding_provider,
        model=(
            settings.gemini_embedding_model
            if settings.embedding_provider.strip().lower() == "gemini"
            else settings.embedding_model
        ),
        dimension=settings.embedding_dimension,
        test_mode=use_test_mode,
    )

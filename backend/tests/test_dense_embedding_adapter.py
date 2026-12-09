"""Focused tests for T-H02 Shared Dense Embedding Adapter (YC 6 & 7, Audit #23)."""

from __future__ import annotations

import asyncio
import concurrent.futures
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.core.config import settings
from app.providers.embedding_adapter import (
    EmbeddingAdapter,
    cosine_similarity,
    verify_db_vector_dimension,
)


def test_e5_prefix_formatting_and_non_e5_skip() -> None:
    e5 = EmbeddingAdapter(provider="local_dense", model="intfloat/multilingual-e5-small", dimension=384, test_mode=True)
    assert e5.format_text_for_embedding("Quang hợp là gì?", "query") == "query: Quang hợp là gì?"
    assert e5.format_text_for_embedding("Cây xanh tạo glucose", "passage") == "passage: Cây xanh tạo glucose"
    # Idempotent if already prefixed
    assert e5.format_text_for_embedding("query: đã có prefix", "query") == "query: đã có prefix"

    bge = EmbeddingAdapter(provider="local_dense", model="BAAI/bge-m3", dimension=1024, test_mode=True)
    assert bge.format_text_for_embedding("Quang hợp là gì?", "query") == "Quang hợp là gì?"


def test_cosine_similarity_edges() -> None:
    assert cosine_similarity([1.0, 0.0], [1.0, 0.0]) == 1.0
    assert cosine_similarity([1.0, 0.0], [0.0, 1.0]) == 0.0
    assert cosine_similarity([], []) == 0.0
    assert cosine_similarity([0.0, 0.0], [1.0, 0.0]) == 0.0
    assert cosine_similarity([1.0], [1.0, 2.0]) == 0.0


def test_cold_start_local_model_thread_safe(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Audit #23: concurrent threads on cold start must load the ONNX model only once."""
    monkeypatch.setattr(settings, "fastembed_cache_path", str(tmp_path / "fastembed_cache"))
    load_calls = 0

    class FakeModel:
        def embed(self, texts: list[str], batch_size: int = 32):
            return [[0.5] * 384 for _ in texts]

    def fake_text_embedding(**_kwargs):
        nonlocal load_calls
        time.sleep(0.05)
        load_calls += 1
        return FakeModel()

    fake_fastembed = SimpleNamespace(
        TextEmbedding=SimpleNamespace(
            list_supported_models=lambda: [{"model": "intfloat/multilingual-e5-small", "dim": 384}],
            __call__=fake_text_embedding,
        )
    )
    # Make TextEmbedding callable with list_supported_models attribute
    class FakeTextEmbeddingClass:
        @staticmethod
        def list_supported_models():
            return [{"model": "intfloat/multilingual-e5-small", "dim": 384}]

        def __new__(cls, **_kwargs):
            return fake_text_embedding(**_kwargs)

    fake_fastembed.TextEmbedding = FakeTextEmbeddingClass
    fake_desc = SimpleNamespace(ModelSource=object, PoolingType=SimpleNamespace(MEAN="mean", CLS="cls"))

    adapter = EmbeddingAdapter(
        provider="local_dense",
        model="intfloat/multilingual-e5-small",
        dimension=384,
        test_mode=False,
    )

    with patch.dict(
        "sys.modules",
        {
            "fastembed": fake_fastembed,
            "fastembed.common.model_description": fake_desc,
        },
    ):
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            futs = [pool.submit(adapter._get_or_load_local_model) for _ in range(8)]
            models = [f.result() for f in futs]

    assert load_calls == 1, f"Expected 1 model load under contention, got {load_calls}"
    assert len({id(m) for m in models}) == 1


def test_verify_db_vector_dimension_fails_on_model_mismatch() -> None:
    class DummyEngine:
        def connect(self):
            raise AssertionError("Should fail before querying DB on model dim mismatch")

    with patch("app.providers.embedding_adapter.settings") as mock_settings:
        mock_settings.embedding_provider = "local_dense"
        mock_settings.embedding_model = "BAAI/bge-m3"
        mock_settings.embedding_dimension = 384
        with pytest.raises(RuntimeError, match="Model dimension mismatch"):
            asyncio.run(verify_db_vector_dimension(DummyEngine(), 384))

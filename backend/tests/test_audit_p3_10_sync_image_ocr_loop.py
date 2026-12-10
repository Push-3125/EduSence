"""Regression tests for P3.10 [H16]: extract_text_from_image safe across sequential loops/threads."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from app.clients.ai_client import AIRequestClient, RemoteLLMAdapter


def test_p3_10_extract_text_from_image_uses_sync_httpx_client_twice_without_loop_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Calling sync extract_text_from_image twice uses sync httpx.Client without touching AsyncClient."""
    calls: list[str] = []

    class _FakeSyncClient:
        def __init__(self, **_kw: object) -> None:
            pass

        def __enter__(self) -> _FakeSyncClient:
            return self

        def __exit__(self, *_a: object) -> None:
            return None

        def post(self, url: str, **_kw: object) -> MagicMock:
            calls.append(url)
            resp = MagicMock()
            resp.raise_for_status = MagicMock()
            resp.json = MagicMock(return_value={"text": f"ocr-result-{len(calls)}"})
            return resp

    monkeypatch.setattr("app.clients.ai_client.httpx.Client", _FakeSyncClient)

    ai_client = AIRequestClient(base_url="http://ai-service:8001", service_token="tok")
    adapter = RemoteLLMAdapter(ai_client=ai_client)

    assert adapter.extract_text_from_image(b"\x89PNG", "image/png") == "ocr-result-1"
    assert adapter.extract_text_from_image(b"\x89PNG", "image/png") == "ocr-result-2"
    assert calls == ["/internal/v1/generate", "/internal/v1/generate"]
    assert ai_client._client is None

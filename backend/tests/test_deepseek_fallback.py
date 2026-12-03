"""Unit tests for DeepSeek secondary AI provider and Gemini -> DeepSeek fallback."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import BaseModel

from app.providers.deepseek_adapter import DeepSeekAdapter
from app.providers.gemini_adapter import GeminiAdapter, GeminiRateLimitError


class _QuizItem(BaseModel):
    question: str
    answer: str


@pytest.mark.asyncio
async def test_deepseek_adapter_agenerate_text_and_structured() -> None:
    """Verify DeepSeekAdapter parses text and structured JSON responses cleanly."""
    adapter = DeepSeekAdapter(api_key="test-key", model="deepseek-chat")

    mock_text_resp = MagicMock()
    mock_text_resp.status_code = 200
    mock_text_resp.json.return_value = {
        "model": "deepseek-chat",
        "choices": [{"message": {"content": "Xin chào từ DeepSeek"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 6, "total_tokens": 16},
    }

    mock_json_resp = MagicMock()
    mock_json_resp.status_code = 200
    mock_json_resp.json.return_value = {
        "model": "deepseek-chat",
        "choices": [
            {
                "message": {"content": '```json\n{"question": "1+1?", "answer": "2"}\n```'},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 15, "completion_tokens": 12, "total_tokens": 27},
    }

    with patch("app.clients.redis_client.get_shared_http_client") as mock_get_client:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(side_effect=[mock_text_resp, mock_json_resp])
        mock_get_client.return_value = mock_client

        text_out = await adapter.agenerate_text("Hello")
        assert text_out.text == "Xin chào từ DeepSeek"
        assert text_out.model == "deepseek-chat"
        assert text_out.total_tokens == 16

        struct_out = await adapter.agenerate_structured("Give quiz", _QuizItem)
        assert struct_out.question == "1+1?"
        assert struct_out.answer == "2"


@pytest.mark.asyncio
async def test_gemini_adapter_falls_back_to_deepseek_on_error() -> None:
    """Verify GeminiAdapter falls back to DeepSeek when Gemini raises GeminiAdapterError."""
    deepseek = DeepSeekAdapter(api_key="test-deepseek-key", model="deepseek-chat")
    adapter = GeminiAdapter(test_mode=False, api_key="dummy-gemini-key", deepseek_adapter=deepseek)

    with (
        patch("app.providers.gemini_adapter.settings.llm_primary_provider", "gemini"),
        patch.object(
            adapter,
            "_execute_with_retry_async",
            side_effect=GeminiRateLimitError("429 quota exceeded"),
        ),
        patch.object(
            deepseek,
            "agenerate_text",
            new=AsyncMock(
                return_value=MagicMock(
                    text="Fallback OK",
                    model="deepseek-chat",
                    total_tokens=20,
                )
            ),
        ) as mock_ds_call,
    ):
        res = await adapter.agenerate_text("Test prompt")
        assert res.text == "Fallback OK"
        assert res.model == "deepseek-chat"
        mock_ds_call.assert_awaited_once()

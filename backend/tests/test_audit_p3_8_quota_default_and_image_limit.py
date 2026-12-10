"""Regression tests for P3.8 [M3]: AI service enforce_quota=True default and image_base64 413 limit."""

from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException

from app.ai_service.quota_router import (
    MAX_OCR_IMAGE_BASE64_CHARS,
    InternalChatRequest,
    InternalGenerateQuestionsRequest,
    InternalGenerateRequest,
    InternalGradeRequest,
    InternalStudyPlanRequest,
    InternalSummarizeRequest,
    RequestRouter,
)


def test_p3_8_enforce_quota_defaults_to_true() -> None:
    """All internal AI request schemas must default enforce_quota=True."""
    uid = uuid.uuid4()
    assert InternalChatRequest(user_id=uid, prompt="hi").enforce_quota is True
    assert InternalGenerateRequest(prompt="hi").enforce_quota is True
    assert InternalSummarizeRequest(user_id=uid, prompt="hi").enforce_quota is True
    assert InternalGenerateQuestionsRequest(user_id=uid, prompt="hi").enforce_quota is True
    assert InternalStudyPlanRequest(user_id=uid, prompt="hi").enforce_quota is True
    assert InternalGradeRequest(user_id=uid).enforce_quota is True


@pytest.mark.asyncio
async def test_p3_8_oversized_image_base64_rejected_413_before_decode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Oversized image_base64 (>10 MB encoded) must fail with HTTP 413 before base64.b64decode runs."""
    monkeypatch.setattr(
        "app.ai_service.quota_router.base64.b64decode",
        lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("b64decode must not be called!")),
    )

    router = RequestRouter()
    oversized = "A" * (MAX_OCR_IMAGE_BASE64_CHARS + 100)
    with pytest.raises(HTTPException) as exc_info:
        await router.handle_generate(
            InternalGenerateRequest(
                mode="image_ocr",
                image_base64=oversized,
                mime_type="image/png",
                enforce_quota=False,
            )
        )
    assert exc_info.value.status_code == 413

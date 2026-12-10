"""Tests for P4.7 [L1]: avatar_url HTTPS scheme & length validation."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas.users import UpdateProfileRequest


def test_avatar_url_accepts_https_and_none() -> None:
    """Valid https:// URLs and None/blank values are accepted."""
    req = UpdateProfileRequest(avatar_url="https://cdn.example.com/avatars/u1.png")
    assert req.avatar_url == "https://cdn.example.com/avatars/u1.png"

    assert UpdateProfileRequest(avatar_url=None).avatar_url is None
    assert UpdateProfileRequest(avatar_url="   ").avatar_url is None


@pytest.mark.parametrize(
    "bad_url",
    [
        "javascript:alert(1)",
        "JAVASCRIPT:alert(document.cookie)",
        "http://example.com/avatar.png",
        "data:image/svg+xml,<svg/>",
        "ftp://example.com/a.png",
        "https://",
        "https://example.com/" + "a" * 2048,
    ],
)
def test_avatar_url_rejects_non_https_and_oversized(bad_url: str) -> None:
    """Non-HTTPS schemes, empty hosts, and >2048-char URLs must be rejected."""
    with pytest.raises(ValidationError):
        UpdateProfileRequest(avatar_url=bad_url)

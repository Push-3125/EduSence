"""Pydantic request and response schemas for tags API."""

from __future__ import annotations

from pydantic import BaseModel


class TagActionResponse(BaseModel):
    """Standardized API response envelope for tag mutation operations."""

    success: bool = True
    message: str


__all__ = [
    "TagActionResponse",
]

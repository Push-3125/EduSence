"""Internal API Layer authentication for EduSense AI Service (§4.3.1 / QAS-03).

Enforces fail-closed validation of `X-Internal-Service-Token` using constant-time
comparison so external clients cannot invoke `/internal/v1/*` endpoints directly.
"""

from __future__ import annotations

import logging
import secrets
from typing import Annotated

from fastapi import Header, HTTPException, status

from app.clients.ai_client import INTERNAL_SERVICE_TOKEN_HEADER
from app.core.config import settings

logger = logging.getLogger("edusense.ai_service.security")


async def verify_internal_service_token(
    x_internal_service_token: Annotated[
        str | None,
        Header(alias=INTERNAL_SERVICE_TOKEN_HEADER),
    ] = None,
) -> str:
    """Validate internal service-to-service token fail-closed.

    Returns HTTP 401 when the header is missing and HTTP 403 when invalid or misconfigured.
    """
    expected = (settings.internal_ai_service_token or "").strip()
    if not expected:
        logger.error("AI Service rejected request: INTERNAL_AI_SERVICE_TOKEN is unconfigured.")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Internal service authentication is not configured.",
        )

    if not x_internal_service_token or not x_internal_service_token.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Missing required {INTERNAL_SERVICE_TOKEN_HEADER} header.",
        )

    provided = x_internal_service_token.strip()
    if not secrets.compare_digest(provided.encode("utf-8"), expected.encode("utf-8")):
        logger.warning("AI Service rejected request with invalid internal service token.")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid internal service token.",
        )

    return provided


__all__ = ["verify_internal_service_token"]

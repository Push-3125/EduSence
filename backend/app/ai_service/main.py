"""Standalone FastAPI entrypoint for the isolated EduSense AI Service (port 8001).

Run inside `edusense-ai` container on the private `internal_net` network:
    uvicorn app.ai_service.main:app --host 0.0.0.0 --port 8001
"""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import FastAPI

from app.ai_service.router import router as internal_ai_router
from app.clients.ai_client import close_ai_client
from app.clients.redis_client import close_redis_client, close_shared_http_client
from app.core.config import settings
from app.core.database import engine, verify_db_vector_dimension
from app.core.logging import configure_structured_logging
from app.middleware.correlation import CorrelationIDMiddleware

logger = logging.getLogger("edusense.ai_service.main")


@asynccontextmanager
async def ai_service_lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    """Verify pgvector dimensions at AI Service startup and close pools cleanly on shutdown."""
    if settings.app_env.strip().lower() != "test":
        await verify_db_vector_dimension(engine, settings.embedding_dimension)
    yield
    await close_ai_client()
    await close_shared_http_client()
    await close_redis_client()
    await engine.dispose()


def create_ai_service_app() -> FastAPI:
    """Create and configure the isolated AI Service FastAPI application."""
    if settings.log_format.strip().lower() == "json":
        configure_structured_logging(service_name="edusense-ai")

    application = FastAPI(
        title="EduSense AI Service (Internal)",
        description="Isolated internal AI inference, embedding, grounding, and grading service.",
        version="1.5.0",
        docs_url="/docs" if settings.debug else None,
        redoc_url=None,
        lifespan=ai_service_lifespan,
    )

    application.add_middleware(CorrelationIDMiddleware, service_name="edusense-ai")
    application.include_router(internal_ai_router)

    @application.get("/health", tags=["health"])
    async def ai_service_health() -> dict[str, str]:
        return {
            "status": "ok",
            "service": "edusense-ai",
            "embedding_model": settings.embedding_model,
            "embedding_dimension": str(settings.embedding_dimension),
            "timestamp": datetime.now(UTC).isoformat(),
        }

    return application


app = create_ai_service_app()

__all__ = ["app", "create_ai_service_app"]

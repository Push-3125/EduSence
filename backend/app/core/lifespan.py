"""Application lifespan event handlers for FastAPI."""

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.clients.redis_client import close_redis_client, close_shared_http_client
from app.core.config import settings
from app.core.database import engine
from app.services.email_service import shutdown_email_executor

logger = logging.getLogger("edusense.lifespan")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage application startup and shutdown lifecycle."""
    logger.info("Starting up %s (env=%s, debug=%s)...", settings.app_name, settings.app_env, settings.debug)
    normalized_env = settings.app_env.strip().lower()
    dev_environments = {"development", "dev", "test", "local"}
    if normalized_env not in dev_environments:
        weak_keys = {
            "edusense-dev-secret-key-change-in-production-min32chars",
            "change-this-to-a-secure-random-secret-key-at-least-32-chars-long",
        }
        if not settings.sepay_api_key or not settings.sepay_api_key.strip():
            raise RuntimeError(
                f"CRITICAL STARTUP ERROR: SEPAY_API_KEY must be configured when APP_ENV='{settings.app_env}'."
            )
        if len(settings.secret_key.strip()) < 32 or settings.secret_key.strip() in weak_keys:
            raise RuntimeError(
                f"CRITICAL STARTUP ERROR: Insecure or default SECRET_KEY is not permitted when APP_ENV='{settings.app_env}'."
            )
        if settings.allow_insecure_webhook:
            raise RuntimeError(
                f"CRITICAL STARTUP ERROR: ALLOW_INSECURE_WEBHOOK must NOT be True when APP_ENV='{settings.app_env}'."
            )

    yield

    logger.info("Shutting down %s: closing background pools and database engine...", settings.app_name)
    shutdown_email_executor(wait=False)
    await close_shared_http_client()
    await close_redis_client()
    await engine.dispose()
    logger.info("Database engine disposed cleanly.")

"""Application lifespan event handlers for FastAPI."""

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.clients.ai_client import close_ai_client
from app.clients.redis_client import close_redis_client, close_shared_http_client
from app.core.config import settings
from app.core.database import engine, verify_db_vector_dimension
from app.services.email_service import shutdown_email_executor

logger = logging.getLogger("edusense.lifespan")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage application startup and shutdown lifecycle."""
    logger.info(
        "Starting up %s (effective APP_ENV='%s', PAYMENTS_ENABLED=%s, debug=%s)...",
        settings.app_name,
        settings.app_env,
        settings.payments_enabled,
        settings.debug,
    )
    normalized_env = settings.app_env.strip().lower()
    dev_environments = {"development", "dev", "test", "local"}
    if normalized_env not in dev_environments:
        weak_keys = {
            "edusense-dev-secret-key-change-in-production-min32chars",
            "change-this-to-a-secure-random-secret-key-at-least-32-chars-long",
        }
        has_webhook_auth = bool(
            (settings.sepay_api_key and settings.sepay_api_key.strip())
            or (settings.sepay_webhook_secret and settings.sepay_webhook_secret.strip())
        )
        if not has_webhook_auth:
            raise RuntimeError(
                f"CRITICAL STARTUP ERROR: SEPAY_API_KEY must be configured when APP_ENV='{settings.app_env}'."
            )
        if not settings.sepay_account_number or settings.sepay_account_number.strip() in ("", "0123456789"):
            raise RuntimeError(
                f"CRITICAL STARTUP ERROR: SEPAY_ACCOUNT_NUMBER must be configured with a real bank account when APP_ENV='{settings.app_env}'."  # noqa: E501
            )
        if len(settings.secret_key.strip()) < 32 or settings.secret_key.strip() in weak_keys:
            raise RuntimeError(
                f"CRITICAL STARTUP ERROR: Insecure or default SECRET_KEY is not permitted when APP_ENV='{settings.app_env}'."  # noqa: E501
            )
        if settings.allow_insecure_webhook:
            raise RuntimeError(
                f"CRITICAL STARTUP ERROR: ALLOW_INSECURE_WEBHOOK must NOT be True when APP_ENV='{settings.app_env}'."
            )
        if settings.forwarded_allow_ips.strip() == "*":
            raise RuntimeError(
                f"CRITICAL STARTUP ERROR: FORWARDED_ALLOW_IPS must NOT be '*' when APP_ENV='{settings.app_env}'."
            )
        if not settings.admin_alert_email or not settings.admin_alert_email.strip():
            logger.warning(
                "SECURITY WARNING: ADMIN_ALERT_EMAIL is not configured in production. "
                "Admin alert notifications for flagged payment transactions will not be emailed."
            )
    else:
        # Idempotently seed/verify demo accounts and sample course data in dev/test/local
        try:
            from app.core.seed_demo import run_demo_seed

            await run_demo_seed()
        except Exception as seed_err:
            logger.warning("Failed to run demo seed on startup: %s", seed_err, exc_info=True)

    # YC 6 & 7: Startup fail-fast check ensuring model & DB pgvector dimension == EMBEDDING_DIMENSION
    if normalized_env != "test":
        await verify_db_vector_dimension(engine, settings.embedding_dimension)

    yield

    logger.info("Shutting down %s: closing background pools and database engine...", settings.app_name)
    shutdown_email_executor(wait=False)
    await close_ai_client()
    await close_shared_http_client()
    await close_redis_client()
    await engine.dispose()
    logger.info("Database engine disposed cleanly.")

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

    yield

    logger.info("Shutting down %s: closing background pools and database engine...", settings.app_name)
    shutdown_email_executor(wait=False)
    await close_shared_http_client()
    await close_redis_client()
    await engine.dispose()
    logger.info("Database engine disposed cleanly.")

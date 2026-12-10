"""SQLAlchemy 2.0 Async database session and engine management."""

import logging
import re
from collections.abc import AsyncGenerator
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from app.core.config import settings

logger = logging.getLogger("edusense.database")

KNOWN_LOCAL_EMBEDDING_DIMS: dict[str, int] = {
    "intfloat/multilingual-e5-small": 384,
    "intfloat/multilingual-e5-base": 768,
    "intfloat/multilingual-e5-large": 1024,
    "BAAI/bge-m3": 1024,
}


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy declarative models."""


class EduSenseAsyncSession(AsyncSession):
    """AsyncSession subclass flushing deferred Redis auth-cache invalidations after commit (R-8)."""

    _supports_post_commit_invalidation = True

    async def commit(self) -> None:
        from app.core.auth_cache import (
            PENDING_AUTH_CACHE_INVALIDATIONS_KEY,
            invalidate_cached_auth_user,
        )

        pending = self.info.pop(PENDING_AUTH_CACHE_INVALIDATIONS_KEY, None)
        await super().commit()
        if pending:
            for uid in pending:
                await invalidate_cached_auth_user(uid)

    async def rollback(self) -> None:
        from app.core.auth_cache import PENDING_AUTH_CACHE_INVALIDATIONS_KEY

        self.info.pop(PENDING_AUTH_CACHE_INVALIDATIONS_KEY, None)
        await super().rollback()


# Global asynchronous SQLAlchemy engine
engine: AsyncEngine = create_async_engine(
    settings.database_url,
    pool_size=settings.database_pool_size,
    max_overflow=settings.database_max_overflow,
    pool_timeout=settings.database_pool_timeout,
    pool_recycle=settings.database_pool_recycle,
    pool_pre_ping=True,
    echo=settings.database_echo,
)

# Global async sessionmaker
async_session_factory = async_sessionmaker(
    bind=engine,
    class_=EduSenseAsyncSession,
    autoflush=False,
    expire_on_commit=False,
)


def create_worker_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return the shared worker session factory (upgraded to lazy singleton in P3.3)."""
    return get_worker_session_factory()


_worker_engine: AsyncEngine | None = None
_worker_session_factory: async_sessionmaker[AsyncSession] | None = None
_worker_event_loop_id: int | None = None


def set_worker_event_loop_id(loop_id: int | None) -> None:
    """Record active Celery worker child event-loop id (called by worker/async_runner.py)."""
    global _worker_event_loop_id
    _worker_event_loop_id = loop_id


def is_running_in_worker_loop() -> bool:
    """Return True when the current running asyncio loop belongs to a Celery worker child."""
    import asyncio

    if _worker_event_loop_id is None:
        return False
    try:
        return id(asyncio.get_running_loop()) == _worker_event_loop_id
    except RuntimeError:
        return False


def get_worker_engine() -> AsyncEngine:
    """Lazy per-worker-process AsyncEngine using NullPool for safe prefork + loop isolation."""
    global _worker_engine
    if _worker_engine is None:
        _worker_engine = create_async_engine(
            settings.database_url,
            poolclass=NullPool,
            echo=False,
        )
    return _worker_engine


def get_worker_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return the shared lazy async_sessionmaker bound to the worker process AsyncEngine."""
    global _worker_session_factory
    if _worker_session_factory is None:
        _worker_session_factory = async_sessionmaker(
            bind=get_worker_engine(),
            class_=EduSenseAsyncSession,
            autoflush=False,
            expire_on_commit=False,
        )
    return _worker_session_factory


async def dispose_worker_engine() -> None:
    """Dispose the lazy worker AsyncEngine cleanly on Celery worker child shutdown."""
    global _worker_engine, _worker_session_factory
    if _worker_engine is not None:
        await _worker_engine.dispose()
        _worker_engine = None
        _worker_session_factory = None


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency for yielding database sessions with automatic cleanup."""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def verify_db_vector_dimension(
    target_engine: AsyncEngine,
    expected_dimension: int | None = None,
    *,
    app_settings: Any = None,
) -> None:
    """Verify configured EMBEDDING_DIMENSION matches known model dim and PostgreSQL pgvector columns."""
    cfg = app_settings or settings
    target_dim = int(expected_dimension or cfg.embedding_dimension)

    provider = str(cfg.embedding_provider).strip().lower()
    if provider == "local_dense":
        model_dim = KNOWN_LOCAL_EMBEDDING_DIMS.get(str(cfg.embedding_model))
        if model_dim is not None and model_dim != target_dim:
            raise RuntimeError(
                f"CRITICAL STARTUP ERROR: Model dimension mismatch for '{cfg.embedding_model}': "
                f"model outputs {model_dim}d but EMBEDDING_DIMENSION={target_dim}."
            )

    query = text(
        """
        SELECT c.relname AS table_name,
               a.attname AS column_name,
               format_type(a.atttypid, a.atttypmod) AS col_type
        FROM pg_attribute a
        JOIN pg_class c ON c.oid = a.attrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND ((c.relname = 'document_chunks' AND a.attname = 'embedding')
               OR (c.relname = 'questions' AND a.attname = 'question_embedding'))
          AND a.attnum > 0
          AND NOT a.attisdropped
        """
    )
    async with target_engine.connect() as conn:
        rows = (await conn.execute(query)).fetchall()

    for table_name, column_name, col_type in rows:
        match = re.search(r"vector\((\d+)\)", str(col_type))
        if not match:
            continue
        db_dim = int(match.group(1))
        if db_dim != target_dim:
            raise RuntimeError(
                f"CRITICAL STARTUP ERROR: Embedding dimension mismatch on {table_name}.{column_name}: "
                f"DB has vector({db_dim}) but EMBEDDING_DIMENSION={target_dim} "
                f"(model={cfg.embedding_model}). Run Alembic migration and re-embed first."
            )

    logger.info(
        "Verified embedding dimensions match EMBEDDING_DIMENSION=%d (provider=%s, model=%s).",
        target_dim,
        cfg.embedding_provider,
        cfg.embedding_model,
    )

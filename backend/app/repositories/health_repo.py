"""Health check repository encapsulating PostgreSQL liveness probe SQL (P6.1 [H18])."""

from __future__ import annotations

from sqlalchemy import text

from app.core.database import async_session_factory


class HealthRepository:
    """Repository executing low-level database connectivity checks."""

    async def ping_database(self) -> int | None:
        """Execute SELECT 1 against PostgreSQL and return the scalar result."""
        async with async_session_factory() as session:
            result = await session.execute(text("SELECT 1"))
            return result.scalar_one_or_none()


__all__ = ["HealthRepository"]

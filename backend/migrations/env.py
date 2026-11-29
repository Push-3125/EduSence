"""Alembic async environment configuration for EduSense."""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

# Import all ORM model modules so Base.metadata includes every table for Alembic autogenerate/check
import app.repositories.ai_usage_repo
import app.repositories.audit_repo
import app.repositories.batch_checkpoint_repo
import app.repositories.chapter_repo
import app.repositories.chat_repo
import app.repositories.chunk_repo
import app.repositories.citation_repo
import app.repositories.clo_repo
import app.repositories.course_repo
import app.repositories.course_summary_repo
import app.repositories.document_repo
import app.repositories.exam_repo
import app.repositories.job_repo
import app.repositories.notification_repo
import app.repositories.payment_repo
import app.repositories.practice_repo
import app.repositories.progress_repo
import app.repositories.question_repo
import app.repositories.quota_repo
import app.repositories.schedule_repo
import app.repositories.study_plan_repo
import app.repositories.summary_repo
import app.repositories.tag_repo
import app.repositories.user_repo  # noqa: F401
from app.core.config import settings
from app.core.database import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = settings.database_url
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Run migrations in 'online' mode with async engine."""
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = settings.database_url

    connectable = async_engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

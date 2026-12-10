"""Seed demo accounts and sample courses for EduSense environments.

Executed once after Alembic migrations (`scripts/run_migrations.py`) or manually
via `python -m app.core.seed_demo` — never during API worker startup lifespan.

Guarantees idempotency and strict security:
- Controlled by `SEED_DEMO_DATA` (defaults to True in dev/test/local, False in production).
- Passwords come exclusively from `DEMO_STUDENT_PASSWORD` and `DEMO_ADMIN_PASSWORD`;
  no hardcoded passwords exist in source code.
- In production, missing or placeholder passwords skip creating demo accounts and log a warning.
- Existing accounts never have their password overwritten.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_cache import invalidate_cached_auth_user
from app.core.config import PLACEHOLDER_SECRET_VALUES, settings
from app.core.database import async_session_factory
from app.core.security import hash_password
from app.repositories.course_repo import Course
from app.repositories.document_repo import Document
from app.repositories.user_repo import Role, User, UserProfile, UserRole

logger = logging.getLogger("edusense.seed")

DEMO_STUDENT_EMAIL = "student@edusense.vn"
DEMO_STUDENT_EDU_EMAIL = "student@edusense.edu.vn"
DEMO_ADMIN_EMAIL = "admin@edusense.vn"
DEMO_ADMIN_EDU_EMAIL = "admin@edusense.edu.vn"

POS361_COURSE_ID = uuid.UUID("68237b55-7d23-4df0-ad93-bcf5d5e9bf56")
_DEV_ENVIRONMENTS = frozenset({"development", "dev", "test", "local"})


def _should_seed_demo_data() -> bool:
    """Resolve effective SEED_DEMO_DATA flag (True by default in dev, False in prod)."""
    if settings.seed_demo_data is not None:
        return bool(settings.seed_demo_data)
    return settings.app_env.strip().lower() in _DEV_ENVIRONMENTS


def _validate_seed_password(raw_password: str, *, env_var_name: str, is_production: bool) -> str | None:
    """Return usable password string or None (logging a warning when skipped)."""
    cleaned = (raw_password or "").strip()
    if not cleaned:
        logger.warning(
            "Skipping demo account creation because %s is not set.",
            env_var_name,
        )
        return None
    if is_production and cleaned.lower() in PLACEHOLDER_SECRET_VALUES:
        logger.warning(
            "Skipping demo account creation in production because %s uses a placeholder value.",
            env_var_name,
        )
        return None
    return cleaned


async def seed_demo_accounts(session: AsyncSession) -> dict[str, Any]:
    """Execute idempotent seed for demo accounts inside an active DB transaction."""
    if not _should_seed_demo_data():
        logger.info(
            "Skipping demo seed (APP_ENV=%s, SEED_DEMO_DATA=%s).",
            settings.app_env,
            settings.seed_demo_data,
        )
        return {"status": "skipped", "reason": f"Disabled for environment: {settings.app_env}"}

    is_production = settings.app_env.strip().lower() not in _DEV_ENVIRONMENTS

    student_pw = _validate_seed_password(
        settings.demo_student_password,
        env_var_name="DEMO_STUDENT_PASSWORD",
        is_production=is_production,
    )
    admin_pw = _validate_seed_password(
        settings.demo_admin_password,
        env_var_name="DEMO_ADMIN_PASSWORD",
        is_production=is_production,
    )

    # 1. Fetch system roles
    student_role_res = await session.execute(select(Role).where(Role.name == "student"))
    student_role = student_role_res.scalar_one_or_none()
    admin_role_res = await session.execute(select(Role).where(Role.name == "admin"))
    admin_role = admin_role_res.scalar_one_or_none()

    if not student_role or not admin_role:
        logger.warning("Required roles ('student', 'admin') not found in database. Skipping seed.")
        return {"status": "failed", "reason": "Roles not found"}

    student_hash = await asyncio.to_thread(hash_password, student_pw) if student_pw else None
    admin_hash = await asyncio.to_thread(hash_password, admin_pw) if admin_pw else None

    async def _upsert_user(
        email: str,
        full_name: str,
        role: Role,
        password_hash: str | None,
        plan_code: str = "pro",
    ) -> User | None:
        user_res = await session.execute(select(User).where(User.email == email))
        user = user_res.scalar_one_or_none()

        if user is None:
            if not password_hash:
                return None
            user = User(
                email=email,
                password_hash=password_hash,
                is_active=True,
                is_email_verified=True,
                current_plan_code=plan_code,
            )
            session.add(user)
            await session.flush()

            session.add(
                UserProfile(
                    user_id=user.id,
                    full_name=full_name,
                    university="Đại học Quốc gia TP.HCM",
                    major="Khoa học Máy tính",
                    academic_year=3,
                )
            )
            session.add(UserRole(user_id=user.id, role_id=role.id))
            await session.flush()
        else:
            # Never overwrite an existing user's password hash.
            prof_res = await session.execute(
                select(UserProfile).where(UserProfile.user_id == user.id)
            )
            if prof_res.scalar_one_or_none() is None:
                session.add(
                    UserProfile(
                        user_id=user.id,
                        full_name=full_name,
                        university="Đại học Quốc gia TP.HCM",
                        major="Khoa học Máy tính",
                        academic_year=3,
                    )
                )

            ur_res = await session.execute(
                select(UserRole).where(
                    UserRole.user_id == user.id,
                    UserRole.role_id == role.id,
                )
            )
            if ur_res.scalar_one_or_none() is None:
                session.add(UserRole(user_id=user.id, role_id=role.id))
            await session.flush()

        await invalidate_cached_auth_user(user.id)
        return user

    student_vn = await _upsert_user(
        DEMO_STUDENT_EMAIL, "Sinh viên Demo", student_role, student_hash, "free"
    )
    await _upsert_user(
        DEMO_STUDENT_EDU_EMAIL, "Sinh viên Demo Edu", student_role, student_hash, "free"
    )
    admin_vn = await _upsert_user(
        DEMO_ADMIN_EMAIL, "Quản trị viên Demo", admin_role, admin_hash, "pro"
    )
    await _upsert_user(
        DEMO_ADMIN_EDU_EMAIL, "Quản trị viên Demo Edu", admin_role, admin_hash, "pro"
    )

    # 2. Ensure course POS 361 belongs to student@edusense.vn when demo student exists
    if student_vn is not None:
        course_res = await session.execute(select(Course).where(Course.id == POS361_COURSE_ID))
        course = course_res.scalar_one_or_none()

        if course is not None:
            if course.user_id != student_vn.id:
                course.user_id = student_vn.id
                course.name = "Tư tưởng Hồ Chí Minh"
                course.course_code = "POS 361"
                course.status = "active"
                await session.flush()

                await session.execute(
                    update(Document)
                    .where(Document.course_id == POS361_COURSE_ID)
                    .values(user_id=student_vn.id)
                )
                await session.flush()
        else:
            session.add(
                Course(
                    id=POS361_COURSE_ID,
                    user_id=student_vn.id,
                    name="Tư tưởng Hồ Chí Minh",
                    course_code="POS 361",
                    semester="HK1",
                    academic_year="2026-2027",
                    instructor="Tự học",
                    status="active",
                )
            )
            await session.flush()

    if student_vn is None and admin_vn is None:
        return {"status": "skipped", "reason": "No demo passwords configured"}

    logger.info(
        "Demo seed completed (student_seeded=%s, admin_seeded=%s).",
        student_vn is not None,
        admin_vn is not None,
    )
    return {
        "status": "success",
        "student_id": str(student_vn.id) if student_vn else None,
        "admin_id": str(admin_vn.id) if admin_vn else None,
        "pos361_course_id": str(POS361_COURSE_ID) if student_vn else None,
    }


async def run_demo_seed() -> dict[str, Any]:
    """Top-level standalone / migration runner that manages its own DB session."""
    async with async_session_factory() as session:
        result = await seed_demo_accounts(session)
        await session.commit()
        return result


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    res = asyncio.run(run_demo_seed())
    print("Seed result:", res)

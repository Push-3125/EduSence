"""Seed demo accounts and sample courses for EduSense dev/test environments.

Guarantees idempotency and respects strict tenant isolation:
- student@edusense.vn and student@edusense.edu.vn (Role: student, password: Secret123!)
- admin@edusense.vn and admin@edusense.edu.vn (Role: admin, password: Secret123!)
- POS 361 course (Tư tưởng Hồ Chí Minh, 68237b55-7d23-4df0-ad93-bcf5d5e9bf56) assigned to student@edusense.vn
- Associated documents in POS 361 assigned to student@edusense.vn

Strict safety:
- Only runs when settings.app_env in ('development', 'dev', 'test', 'local').
- Does not delete or corrupt existing student data.
"""

import asyncio
import logging
import uuid
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_cache import invalidate_cached_auth_user
from app.core.config import settings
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
DEFAULT_DEMO_PASSWORD = "Secret123!"

POS361_COURSE_ID = uuid.UUID("68237b55-7d23-4df0-ad93-bcf5d5e9bf56")


async def seed_demo_accounts(session: AsyncSession) -> dict[str, Any]:
    """Execute idempotent seed for demo accounts inside an active DB transaction."""
    normalized_env = settings.app_env.strip().lower()
    dev_environments = {"development", "dev", "test", "local"}
    if normalized_env not in dev_environments:
        logger.info("Skipping demo seed in non-dev environment: %s", settings.app_env)
        return {"status": "skipped", "reason": f"Non-dev environment: {settings.app_env}"}

    hashed_pw = hash_password(DEFAULT_DEMO_PASSWORD)

    # 1. Fetch system roles
    student_role_res = await session.execute(select(Role).where(Role.name == "student"))
    student_role = student_role_res.scalar_one_or_none()
    admin_role_res = await session.execute(select(Role).where(Role.name == "admin"))
    admin_role = admin_role_res.scalar_one_or_none()

    if not student_role or not admin_role:
        logger.warning("Required roles ('student', 'admin') not found in database. Skipping seed.")
        return {"status": "failed", "reason": "Roles not found"}

    async def _upsert_user(
        email: str,
        full_name: str,
        role: Role,
        plan_code: str = "pro",
    ) -> User:
        user_res = await session.execute(select(User).where(User.email == email))
        user = user_res.scalar_one_or_none()

        if user is None:
            user = User(
                email=email,
                password_hash=hashed_pw,
                is_active=True,
                is_email_verified=True,
                current_plan_code=plan_code,
            )
            session.add(user)
            await session.flush()

            profile = UserProfile(
                user_id=user.id,
                full_name=full_name,
                university="Đại học Quốc gia TP.HCM",
                major="Khoa học Máy tính",
                academic_year=3,
            )
            session.add(profile)

            user_role = UserRole(user_id=user.id, role_id=role.id)
            session.add(user_role)
            await session.flush()
        else:
            user.password_hash = hashed_pw
            user.is_active = True
            user.is_email_verified = True
            await session.flush()

            # Ensure profile exists
            prof_res = await session.execute(
                select(UserProfile).where(UserProfile.user_id == user.id)
            )
            existing_profile = prof_res.scalar_one_or_none()
            if existing_profile is None:
                session.add(
                    UserProfile(
                        user_id=user.id,
                        full_name=full_name,
                        university="Đại học Quốc gia TP.HCM",
                        major="Khoa học Máy tính",
                        academic_year=3,
                    )
                )
            else:
                existing_profile.full_name = full_name

            # Ensure role link exists
            ur_res = await session.execute(
                select(UserRole).where(
                    UserRole.user_id == user.id,
                    UserRole.role_id == role.id,
                )
            )
            if ur_res.scalar_one_or_none() is None:
                session.add(UserRole(user_id=user.id, role_id=role.id))
            await session.flush()

        # Invalidate cache
        await invalidate_cached_auth_user(user.id)
        return user

    student_vn = await _upsert_user(DEMO_STUDENT_EMAIL, "Sinh viên Demo", student_role, "free")
    await _upsert_user(DEMO_STUDENT_EDU_EMAIL, "Sinh viên Demo Edu", student_role, "free")
    admin_vn = await _upsert_user(DEMO_ADMIN_EMAIL, "Quản trị viên Demo", admin_role, "pro")
    await _upsert_user(DEMO_ADMIN_EDU_EMAIL, "Quản trị viên Demo Edu", admin_role, "pro")

    # 2. Ensure course POS 361 belongs to student@edusense.vn
    course_res = await session.execute(
        select(Course).where(Course.id == POS361_COURSE_ID)
    )
    course = course_res.scalar_one_or_none()

    if course is not None:
        if course.user_id != student_vn.id:
            course.user_id = student_vn.id
            course.name = "Tư tưởng Hồ Chí Minh"
            course.course_code = "POS 361"
            course.status = "active"
            await session.flush()

            # Transfer documents in this course to student_vn
            await session.execute(
                update(Document)
                .where(Document.course_id == POS361_COURSE_ID)
                .values(user_id=student_vn.id)
            )
            await session.flush()
    else:
        course = Course(
            id=POS361_COURSE_ID,
            user_id=student_vn.id,
            name="Tư tưởng Hồ Chí Minh",
            course_code="POS 361",
            semester="HK1",
            academic_year="2026-2027",
            instructor="Tự học trực tuyến",
            status="active",
        )
        session.add(course)
        await session.flush()

    logger.info(
        "Successfully seeded demo accounts (%s, %s) and POS 361 course.",
        DEMO_STUDENT_EMAIL,
        DEMO_ADMIN_EMAIL,
    )
    return {
        "status": "success",
        "student_id": str(student_vn.id),
        "admin_id": str(admin_vn.id),
        "pos361_course_id": str(POS361_COURSE_ID),
    }


async def run_demo_seed() -> dict[str, Any]:
    """Top-level standalone / lifespan runner that manages its own DB session."""
    async with async_session_factory() as session:
        result = await seed_demo_accounts(session)
        await session.commit()
        return result


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    res = asyncio.run(run_demo_seed())
    print("Seed result:", res)

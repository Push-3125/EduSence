"""Tests for 6-digit registration OTP generation, verification, and resend."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.security import hash_token
from app.main import app
from app.repositories.audit_repo import AuditRepository
from app.repositories.user_repo import Role, User, UserProfile, UserRepository, VerificationToken
from app.services.auth_service import AuthService, get_auth_service


class FakeOtpUserRepo(UserRepository):
    """In-memory fake UserRepository for testing 6-digit registration OTP flows."""

    def __init__(self) -> None:
        self.users_by_email: dict[str, User] = {}
        self.users_by_id: dict[uuid.UUID, User] = {}
        self.tokens: list[VerificationToken] = []
        self.role_student = Role(
            id=uuid.uuid4(), name="student", description="Student", created_at=datetime.now(UTC)
        )

    async def get_by_email(self, email: str) -> User | None:
        return self.users_by_email.get(email.lower().strip())

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return self.users_by_id.get(user_id)

    async def get_role_by_name(self, name: str) -> Role | None:
        return self.role_student

    async def create_user(
        self,
        email: str,
        password_hash: str,
        full_name: str,
        role_name: str = "student",
        current_plan_code: str = "free",
        is_email_verified: bool = False,
        avatar_url: str | None = None,
    ) -> User:
        uid = uuid.uuid4()
        now = datetime.now(UTC)
        user = User(
            id=uid,
            email=email,
            password_hash=password_hash,
            current_plan_code=current_plan_code,
            is_active=True,
            is_email_verified=is_email_verified,
            created_at=now,
            updated_at=now,
        )
        user.role = self.role_student
        user.profile = UserProfile(
            id=uuid.uuid4(),
            user_id=uid,
            full_name=full_name,
            created_at=now,
            updated_at=now,
        )
        self.users_by_email[email] = user
        self.users_by_id[uid] = user
        return user

    async def create_verification_token(
        self,
        user_id: uuid.UUID,
        purpose: str,
        token_hash: str,
        expires_at: datetime,
    ) -> VerificationToken:
        rec = VerificationToken(
            id=uuid.uuid4(),
            user_id=user_id,
            purpose=purpose,
            token_hash=token_hash,
            expires_at=expires_at,
            attempt_count=0,
            created_at=datetime.now(UTC),
        )
        self.tokens.append(rec)
        return rec

    async def consume_active_tokens_for_user(self, user_id: uuid.UUID, purpose: str) -> None:
        now = datetime.now(UTC)
        for t in self.tokens:
            if t.user_id == user_id and t.purpose == purpose and t.consumed_at is None:
                t.consumed_at = now

    async def get_valid_verification_token(
        self,
        token_hash: str,
        purpose: str,
        user_id: uuid.UUID | None = None,
    ) -> VerificationToken | None:
        now = datetime.now(UTC)
        for t in reversed(self.tokens):
            if (
                t.token_hash == token_hash
                and t.purpose == purpose
                and t.consumed_at is None
                and t.expires_at > now
                and t.attempt_count < 5
                and (user_id is None or t.user_id == user_id)
            ):
                return t
        return None

    async def get_latest_active_verification_token_for_user(
        self, user_id: uuid.UUID, purpose: str
    ) -> VerificationToken | None:
        now = datetime.now(UTC)
        for t in reversed(self.tokens):
            if (
                t.user_id == user_id
                and t.purpose == purpose
                and t.consumed_at is None
                and t.expires_at > now
            ):
                return t
        return None

    async def increment_token_attempts(self, token_id: uuid.UUID) -> int:
        for t in self.tokens:
            if t.id == token_id:
                t.attempt_count += 1
                return t.attempt_count
        return 0

    async def consume_verification_token(
        self, token_id: uuid.UUID, consumed_at: datetime | None = None
    ) -> bool:
        for t in self.tokens:
            if t.id == token_id:
                t.consumed_at = consumed_at or datetime.now(UTC)
                return True
        return False

    async def mark_email_verified(self, user_id: uuid.UUID) -> None:
        user = self.users_by_id.get(user_id)
        if user is not None:
            user.is_email_verified = True


class FakeAuditRepo(AuditRepository):
    def __init__(self) -> None:
        pass

    async def log_event(self, **kwargs: Any) -> Any:
        return None


@pytest.mark.asyncio
async def test_register_verify_and_resend_6_digit_otp_flow() -> None:
    """Verify POST /register generates 6-digit OTP, /resend-otp issues new OTP, and /verify-otp verifies email."""
    repo = FakeOtpUserRepo()
    auth_service = AuthService(user_repo=repo, audit_repo=FakeAuditRepo())
    app.dependency_overrides[get_auth_service] = lambda: auth_service

    try:
        with patch("app.api.v1.auth.settings.debug", True), patch(
            "app.api.v1.auth.settings.app_env", "development"
        ):
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://testserver"
            ) as client:
                reg_resp = await client.post(
                    "/api/v1/auth/register",
                    json={
                        "email": "otp_student@edusense.vn",
                        "password": "StrongPassword123!",
                        "full_name": "OTP Student",
                    },
                )
                assert reg_resp.status_code == 201
                reg_body = reg_resp.json()
                otp1 = reg_body["dev_otp"]
                assert otp1 is not None and len(otp1) == 6 and otp1.isdigit()
                assert reg_body["data"]["is_email_verified"] is False

                # Wrong OTP fails with 400
                bad_resp = await client.post(
                    "/api/v1/auth/verify-otp",
                    json={"email": "otp_student@edusense.vn", "otp": "000000" if otp1 != "000000" else "999999"},
                )
                assert bad_resp.status_code == 400

                # Resend OTP issues a new 6-digit code and invalidates old code
                resend_resp = await client.post(
                    "/api/v1/auth/resend-otp",
                    json={"email": "otp_student@edusense.vn"},
                )
                assert resend_resp.status_code == 200
                otp2 = resend_resp.json()["dev_otp"]
                assert otp2 is not None and len(otp2) == 6 and otp2.isdigit()

                # Verify with latest 6-digit OTP succeeds
                verify_resp = await client.post(
                    "/api/v1/auth/verify-otp",
                    json={"email": "otp_student@edusense.vn", "otp": otp2},
                )
                assert verify_resp.status_code == 200
                assert verify_resp.json()["data"]["is_email_verified"] is True
    finally:
        app.dependency_overrides.clear()

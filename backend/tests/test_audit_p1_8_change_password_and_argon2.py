"""Regression tests for P1.8 [H7]: change_password session revocation + Argon2 offloaded via to_thread."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from app.services.auth_service import AuthService, InvalidSessionError
from tests.test_auth_password_reset import FakeUserRepository

APP_ROOT = Path(__file__).resolve().parent.parent / "app"


def test_p1_8_no_direct_argon2_calls_inside_async_functions() -> None:
    """Every hash_password / verify_password call in async def must be wrapped in asyncio.to_thread."""
    violations: list[str] = []
    for py_file in sorted(APP_ROOT.rglob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if not isinstance(node, ast.AsyncFunctionDef):
                continue
            for inner in ast.walk(node):
                if not isinstance(inner, ast.Call):
                    continue
                if isinstance(inner.func, ast.Name) and inner.func.id in {
                    "hash_password",
                    "verify_password",
                }:
                    rel = py_file.relative_to(APP_ROOT).as_posix()
                    violations.append(f"{rel}:{inner.lineno} direct {inner.func.id}() in async def {node.name}")
    assert not violations, f"Blocking Argon2 calls inside async def: {violations}"


@pytest.mark.asyncio
async def test_p1_8_change_password_revokes_old_sessions_and_issues_fresh_tokens() -> None:
    """Changing password revokes old refresh sessions and issues a fresh valid token pair."""
    repo = FakeUserRepository()
    service = AuthService(user_repo=repo)

    old_pw = "InitialP@ssw0rd123!"
    new_pw = "RotatedP@ssw0rd456!"
    await service.register_user(
        email="rotate.user@university.edu.vn",
        password=old_pw,
        full_name="Rotate User",
    )
    user = await repo.get_by_email("rotate.user@university.edu.vn")
    assert user is not None
    user.is_email_verified = True

    initial_tokens = await service.login_user(
        email=user.email,
        password=old_pw,
        ip_address="127.0.0.1",
        user_agent="pytest",
    )

    # Change password must revoke old refresh token and return fresh tokens
    new_tokens = await service.change_password(
        user_id=user.id,
        current_password=old_pw,
        new_password=new_pw,
        ip_address="127.0.0.1",
        user_agent="pytest",
    )
    assert new_tokens is not None
    assert new_tokens.access_token
    assert new_tokens.refresh_token
    assert new_tokens.refresh_token != initial_tokens.refresh_token

    # Old refresh token must be rejected
    with pytest.raises(InvalidSessionError):
        await service.refresh_access_token(initial_tokens.refresh_token)

    # New refresh token must work
    refreshed_access = await service.refresh_access_token(new_tokens.refresh_token)
    assert refreshed_access

    # Login with new password must still work
    login_tokens = await service.login_user(
        email=user.email,
        password=new_pw,
        ip_address="127.0.0.1",
        user_agent="pytest",
    )
    assert login_tokens.access_token

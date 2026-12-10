"""Regression tests for P1.7 [H2]: Role.users must use lazy='raise' and never load all users on create_user."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.exc import InvalidRequestError
from sqlalchemy.orm import Session

from app.models.user import Role, User, UserProfile, UserRole


def _create_sqlite_auth_tables(engine) -> None:  # type: ignore[no-untyped-def]
    """Create minimal roles/users/user_profiles/user_roles tables in SQLite (bypassing PG-only indexes)."""
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE roles ("
                "id CHAR(32) PRIMARY KEY, name VARCHAR(50) UNIQUE NOT NULL, "
                "description VARCHAR(255), created_at DATETIME DEFAULT CURRENT_TIMESTAMP, "
                "updated_at DATETIME DEFAULT CURRENT_TIMESTAMP)"
            )
        )
        conn.execute(
            text(
                "CREATE TABLE users ("
                "id CHAR(32) PRIMARY KEY, email VARCHAR(255) UNIQUE NOT NULL, "
                "password_hash VARCHAR(255) NOT NULL, is_active BOOLEAN NOT NULL DEFAULT 1, "
                "is_email_verified BOOLEAN NOT NULL DEFAULT 0, "
                "current_plan_code VARCHAR(30) NOT NULL DEFAULT 'free', "
                "ai_data_consent BOOLEAN NOT NULL DEFAULT 0, "
                "ai_consent_accepted_at DATETIME NULL, "
                "last_login_at DATETIME NULL, "
                "created_at DATETIME DEFAULT CURRENT_TIMESTAMP, "
                "updated_at DATETIME DEFAULT CURRENT_TIMESTAMP)"
            )
        )
        conn.execute(
            text(
                "CREATE TABLE user_profiles ("
                "id CHAR(32) PRIMARY KEY, user_id CHAR(32) UNIQUE NOT NULL, "
                "full_name VARCHAR(255) NOT NULL, display_name VARCHAR(255), "
                "avatar_url VARCHAR(500), phone_number VARCHAR(50), "
                "university VARCHAR(255), major VARCHAR(255), academic_year INTEGER, "
                "created_at DATETIME DEFAULT CURRENT_TIMESTAMP, "
                "updated_at DATETIME DEFAULT CURRENT_TIMESTAMP)"
            )
        )
        conn.execute(
            text(
                "CREATE TABLE user_roles ("
                "id CHAR(32) PRIMARY KEY, user_id CHAR(32) NOT NULL, role_id CHAR(32) NOT NULL, "
                "assigned_at DATETIME DEFAULT CURRENT_TIMESTAMP, "
                "created_at DATETIME DEFAULT CURRENT_TIMESTAMP)"
            )
        )


def test_p1_7_role_users_relationship_is_lazy_raise() -> None:
    """Role.users must use lazy='raise' to forbid accidental full-table loads."""
    rel = Role.__mapper__.relationships["users"]
    assert rel.lazy == "raise", f"Expected Role.users lazy='raise', got {rel.lazy!r}"


def test_p1_7_loading_role_with_100_users_does_not_query_users_table() -> None:
    """Selecting Role when 100 users exist must emit constant SQL count and never touch users/user_profiles."""
    engine = create_engine("sqlite:///:memory:")
    _create_sqlite_auth_tables(engine)

    with Session(engine) as seed_sess:
        role = Role(id=uuid.uuid4(), name="student", description="Student")
        seed_sess.add(role)
        seed_sess.flush()
        for i in range(100):
            u = User(
                id=uuid.uuid4(),
                email=f"student{i}@example.edu",
                password_hash="argon2-hash",
                current_plan_code="free",
                is_active=True,
                is_email_verified=True,
            )
            seed_sess.add(u)
            seed_sess.flush()
            seed_sess.add(UserProfile(id=uuid.uuid4(), user_id=u.id, full_name=f"Student {i}"))
            seed_sess.add(UserRole(id=uuid.uuid4(), user_id=u.id, role_id=role.id))
        seed_sess.commit()

    executed_sql: list[str] = []

    @event.listens_for(engine, "before_cursor_execute")
    def _track_sql(conn, cursor, statement, parameters, context, executemany):  # type: ignore[no-untyped-def]
        executed_sql.append(statement)

    with Session(engine) as query_sess:
        fetched_role = query_sess.execute(select(Role).where(Role.name == "student")).scalar_one()
        assert fetched_role.name == "student"

        # Constant query count: 1 query on roles, 0 queries on users/user_profiles
        assert len(executed_sql) == 1, f"Unexpected extra queries: {executed_sql}"
        assert all("FROM users" not in sql for sql in executed_sql)
        assert all("FROM user_profiles" not in sql for sql in executed_sql)

        # Accessing Role.users without explicit loader must raise InvalidRequestError
        with pytest.raises(InvalidRequestError):
            _ = fetched_role.users

    engine.dispose()

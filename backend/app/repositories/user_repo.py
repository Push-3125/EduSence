"""User repository and SQLAlchemy models for User, UserProfile, Role, UserRole, RefreshSession, and VerificationToken."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    or_,
    select,
    text,
    update,
)
from sqlalchemy.dialects.postgresql import INET, UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import (
    Mapped,
    contains_eager,
    joinedload,
    mapped_column,
    relationship,
    selectinload,
)
from sqlalchemy.orm.attributes import set_committed_value

from app.core.auth_cache import invalidate_cached_auth_user
from app.core.database import Base, get_db


class SubscriptionPlan(Base):
    """Subscription plan catalog model representing subscription_plans table."""

    __tablename__ = "subscription_plans"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    price_vnd: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    duration_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class User(Base):
    """User account model representing users table."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_email_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    current_plan_code: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("subscription_plans.code", onupdate="CASCADE", ondelete="RESTRICT"),
        default="free",
        nullable=False,
    )
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    profile: Mapped["UserProfile"] = relationship(
        "UserProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    roles: Mapped[list["Role"]] = relationship(
        "Role",
        secondary="user_roles",
        back_populates="users",
        lazy="selectin",
    )
    refresh_sessions: Mapped[list["RefreshSession"]] = relationship(
        "RefreshSession",
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="select",
    )
    verification_tokens: Mapped[list["VerificationToken"]] = relationship(
        "VerificationToken",
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="select",
    )
    __table_args__ = (
        UniqueConstraint("email", name="uq_users_email"),
        Index("idx_users_email_lower", text("lower(email::text)")),
        Index("idx_users_active_created", "is_active", text("created_at DESC")),
    )


class UserProfile(Base):
    """Personal profile information model representing user_profiles table."""

    __tablename__ = "user_profiles"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    phone_number: Mapped[str | None] = mapped_column(String(20), nullable=True)
    university: Mapped[str | None] = mapped_column(String(255), nullable=True)
    major: Mapped[str | None] = mapped_column(String(255), nullable=True)
    academic_year: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    user: Mapped["User"] = relationship("User", back_populates="profile")


class Role(Base):
    """RBAC Role model representing roles table."""

    __tablename__ = "roles"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    users: Mapped[list["User"]] = relationship(
        "User",
        secondary="user_roles",
        back_populates="roles",
        lazy="selectin",
    )


class UserRole(Base):
    """User to Role association model representing user_roles table."""

    __tablename__ = "user_roles"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("roles.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    __table_args__ = (
        UniqueConstraint("user_id", "role_id", name="uq_user_roles_user_role"),
        Index("idx_user_roles_role_id", "role_id"),
    )


class RefreshSession(Base):
    """Refresh session persistence model representing refresh_sessions table."""

    __tablename__ = "refresh_sessions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(
        INET().with_variant(String(45), "sqlite"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped["User"] = relationship("User", back_populates="refresh_sessions")

    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_refresh_sessions_token_hash"),
        Index("idx_refresh_sessions_user_revoked_expiry", "user_id", "revoked_at", "expires_at"),
    )


class VerificationToken(Base):
    """Verification and password reset token model representing verification_tokens table."""

    __tablename__ = "verification_tokens"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    purpose: Mapped[str] = mapped_column(String(30), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    attempt_count: Mapped[int] = mapped_column(
        SmallInteger, default=0, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped["User"] = relationship("User", back_populates="verification_tokens")

    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_verification_tokens_hash"),
        Index("idx_verification_tokens_user_purpose_expiry", "user_id", "purpose", "expires_at"),
    )


class UserRepository:
    """Repository handling database operations for User, UserProfile, RefreshSession, and VerificationToken."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        """Fetch user by primary UUID with profile and roles eagerly loaded."""
        stmt = (
            select(User)
            .options(joinedload(User.profile), selectinload(User.roles))
            .where(User.id == user_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_email(self, email: str) -> User | None:
        """Fetch user by email (case-insensitive) with profile and roles eagerly loaded."""
        stmt = (
            select(User)
            .options(joinedload(User.profile), selectinload(User.roles))
            .where(func.lower(User.email) == email.lower().strip())
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_role_by_name(self, name: str) -> Role | None:
        """Fetch an RBAC role by its unique name."""
        stmt = select(Role).where(Role.name == name)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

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
        """Create a user, associated user profile, and assign default RBAC role.

        Args:
            email: Unique user email address.
            password_hash: Secure Argon2id hashed password.
            full_name: Student full name.
            role_name: RBAC role name (defaults to 'student').
            current_plan_code: Subscription plan code (defaults to 'free').
            is_email_verified: Whether the email is pre-verified (e.g. via OAuth).
            avatar_url: Optional initial profile avatar URL.

        Returns:
            The newly created User model instance with profile and roles loaded.
        """
        role = await self.get_role_by_name(role_name)
        if not role:
            role = Role(name=role_name, description=f"Default {role_name} role.")
            self.session.add(role)
            await self.session.flush()

        user = User(
            email=email.lower().strip(),
            password_hash=password_hash,
            current_plan_code=current_plan_code,
            is_active=True,
            is_email_verified=is_email_verified,
        )
        self.session.add(user)
        await self.session.flush()

        profile = UserProfile(
            user_id=user.id,
            full_name=full_name.strip(),
            avatar_url=avatar_url,
        )
        self.session.add(profile)

        user_role = UserRole(
            user_id=user.id,
            role_id=role.id,
        )
        self.session.add(user_role)
        await self.session.flush()

        # Link instances in memory without triggering async lazy-loading (MissingGreenlet)
        set_committed_value(user, "profile", profile)
        set_committed_value(user, "roles", [role])

        return user

    async def create_oauth_user(
        self,
        email: str,
        password_hash: str,
        full_name: str,
        avatar_url: str | None = None,
        role_name: str = "student",
        current_plan_code: str = "free",
    ) -> User:
        """Helper to create an OAuth-authenticated user with verified email."""
        return await self.create_user(
            email=email,
            password_hash=password_hash,
            full_name=full_name,
            role_name=role_name,
            current_plan_code=current_plan_code,
            is_email_verified=True,
            avatar_url=avatar_url,
        )

    async def mark_email_verified(self, user_id: uuid.UUID) -> None:
        """Mark user's email address as verified."""
        stmt = (
            update(User)
            .where(User.id == user_id)
            .values(is_email_verified=True, updated_at=datetime.now(UTC))
        )
        await self.session.execute(stmt)
        await self.session.flush()
        await invalidate_cached_auth_user(user_id)

    async def get_profile_by_user_id(
        self, user_id: uuid.UUID
    ) -> UserProfile | None:
        """Fetch user profile by user UUID with user relationship loaded."""
        stmt = (
            select(UserProfile)
            .options(joinedload(UserProfile.user))
            .where(UserProfile.user_id == user_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def update_profile(
        self, user_id: uuid.UUID, **fields: Any
    ) -> UserProfile | None:
        """Update fields on a user profile record and flush changes."""
        stmt = (
            select(UserProfile)
            .options(joinedload(UserProfile.user))
            .where(UserProfile.user_id == user_id)
        )
        result = await self.session.execute(stmt)
        profile = result.scalar_one_or_none()
        if not profile:
            return None

        allowed_fields = {
            "full_name",
            "display_name",
            "avatar_url",
            "phone_number",
            "university",
            "major",
            "academic_year",
        }
        for key, value in fields.items():
            if key in allowed_fields:
                setattr(profile, key, value)

        profile.updated_at = datetime.now(UTC)
        await self.session.flush()
        await invalidate_cached_auth_user(user_id)
        return profile

    async def update_profile_avatar(
        self, user_id: uuid.UUID, avatar_url: str
    ) -> None:
        """Update user profile avatar URL."""
        stmt = (
            update(UserProfile)
            .where(UserProfile.user_id == user_id)
            .values(avatar_url=avatar_url, updated_at=datetime.now(UTC))
        )
        await self.session.execute(stmt)
        await self.session.flush()
        await invalidate_cached_auth_user(user_id)

    async def update_last_login(
        self,
        user_id: uuid.UUID,
        login_at: datetime | None = None,
    ) -> None:
        """Update last_login_at timestamp on a user record."""
        stmt = (
            update(User)
            .where(User.id == user_id)
            .values(last_login_at=login_at or datetime.now(UTC))
        )
        await self.session.execute(stmt)
        await self.session.flush()

    async def create_refresh_session(
        self,
        user_id: uuid.UUID,
        token_hash: str,
        expires_at: datetime,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> RefreshSession:
        """Create and persist a new refresh session."""
        session = RefreshSession(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        self.session.add(session)
        await self.session.flush()
        return session

    async def get_refresh_session_by_hash(
        self, token_hash: str
    ) -> RefreshSession | None:
        """Lookup a refresh session by its SHA-256 token hash."""
        stmt = select(RefreshSession).where(RefreshSession.token_hash == token_hash)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def revoke_refresh_session(
        self,
        token_hash: str,
        revoked_at: datetime | None = None,
    ) -> bool:
        """Revoke an active refresh session by its token hash."""
        stmt = (
            update(RefreshSession)
            .where(
                RefreshSession.token_hash == token_hash,
                RefreshSession.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at or datetime.now(UTC))
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return bool((getattr(result, "rowcount", 0) or 0) > 0)

    async def revoke_all_user_sessions(
        self,
        user_id: uuid.UUID,
        revoked_at: datetime | None = None,
    ) -> int:
        """Revoke all active refresh sessions for a specific user."""
        stmt = (
            update(RefreshSession)
            .where(
                RefreshSession.user_id == user_id,
                RefreshSession.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at or datetime.now(UTC))
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return int(getattr(result, "rowcount", 0) or 0)

    async def update_session_last_used(
        self,
        session_id: uuid.UUID,
        last_used_at: datetime | None = None,
    ) -> None:
        """Update last_used_at timestamp on a refresh session."""
        stmt = (
            update(RefreshSession)
            .where(RefreshSession.id == session_id)
            .values(last_used_at=last_used_at or datetime.now(UTC))
        )
        await self.session.execute(stmt)
        await self.session.flush()

    async def create_verification_token(
        self,
        user_id: uuid.UUID,
        purpose: str,
        token_hash: str,
        expires_at: datetime,
    ) -> VerificationToken:
        """Create and persist a single-use verification or password reset token."""
        token_record = VerificationToken(
            user_id=user_id,
            purpose=purpose,
            token_hash=token_hash,
            expires_at=expires_at,
            attempt_count=0,
        )
        self.session.add(token_record)
        await self.session.flush()
        return token_record

    async def get_valid_verification_token(
        self,
        token_hash: str,
        purpose: str,
        user_id: uuid.UUID | None = None,
    ) -> VerificationToken | None:
        """Lookup an unconsumed, unexpired verification token by token hash and purpose."""
        now = datetime.now(UTC)
        filters = [
            VerificationToken.token_hash == token_hash,
            VerificationToken.purpose == purpose,
            VerificationToken.consumed_at.is_(None),
            VerificationToken.expires_at > now,
            VerificationToken.attempt_count < 5,
        ]
        if user_id is not None:
            filters.append(VerificationToken.user_id == user_id)
        stmt = select(VerificationToken).where(*filters).order_by(VerificationToken.created_at.desc())
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def consume_active_tokens_for_user(
        self,
        user_id: uuid.UUID,
        purpose: str,
    ) -> None:
        """Invalidate any previous unconsumed tokens for a user & purpose before issuing a new OTP."""
        if getattr(self, "session", None) is None:
            return
        stmt = (
            update(VerificationToken)
            .where(
                VerificationToken.user_id == user_id,
                VerificationToken.purpose == purpose,
                VerificationToken.consumed_at.is_(None),
            )
            .values(consumed_at=datetime.now(UTC))
        )
        await self.session.execute(stmt)
        await self.session.flush()

    async def get_latest_active_verification_token_for_user(
        self,
        user_id: uuid.UUID,
        purpose: str,
    ) -> VerificationToken | None:
        """Return latest unconsumed, unexpired token for a user (used to track failed OTP attempts)."""
        if getattr(self, "session", None) is None:
            return None
        now = datetime.now(UTC)
        stmt = (
            select(VerificationToken)
            .where(
                VerificationToken.user_id == user_id,
                VerificationToken.purpose == purpose,
                VerificationToken.consumed_at.is_(None),
                VerificationToken.expires_at > now,
            )
            .order_by(VerificationToken.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_verification_token_by_hash(
        self,
        token_hash: str,
        purpose: str | None = None,
    ) -> VerificationToken | None:
        """Lookup any verification token by its hash regardless of expiration or consumption."""
        stmt = select(VerificationToken).where(VerificationToken.token_hash == token_hash)
        if purpose:
            stmt = stmt.where(VerificationToken.purpose == purpose)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def consume_verification_token(
        self,
        token_id: uuid.UUID,
        consumed_at: datetime | None = None,
    ) -> bool:
        """Mark a verification token as consumed at current or specified timestamp."""
        stmt = (
            update(VerificationToken)
            .where(VerificationToken.id == token_id)
            .values(consumed_at=consumed_at or datetime.now(UTC))
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return bool((getattr(result, "rowcount", 0) or 0) > 0)

    async def increment_token_attempts(self, token_id: uuid.UUID) -> int:
        """Increment attempt_count for a verification token."""
        stmt = (
            update(VerificationToken)
            .where(VerificationToken.id == token_id)
            .values(attempt_count=VerificationToken.attempt_count + 1)
            .returning(VerificationToken.attempt_count)
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        new_count = result.scalar_one_or_none()
        return int(new_count) if new_count is not None else 0

    async def update_user_password(
        self,
        user_id: uuid.UUID,
        password_hash: str,
    ) -> bool:
        """Update password_hash for a user."""
        stmt = (
            update(User)
            .where(User.id == user_id)
            .values(password_hash=password_hash, updated_at=datetime.now(UTC))
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        updated = bool((getattr(result, "rowcount", 0) or 0) > 0)
        if updated:
            await invalidate_cached_auth_user(user_id)
        return updated

    async def update_user_plan(
        self,
        user_id: uuid.UUID,
        plan_code: str,
    ) -> bool:
        """Update current_plan_code for a user."""
        stmt = (
            update(User)
            .where(User.id == user_id)
            .values(current_plan_code=plan_code, updated_at=datetime.now(UTC))
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        updated = bool((getattr(result, "rowcount", 0) or 0) > 0)
        if updated:
            await invalidate_cached_auth_user(user_id)
        return updated

    async def list_users(
        self,
        page: int = 1,
        page_size: int = 20,
        search: str | None = None,
        is_active: bool | None = None,
        plan_code: str | None = None,
        role_name: str | None = None,
    ) -> tuple[list[User], int]:
        """Query users with pagination, optional search, and filtering by status, plan, and role.

        Args:
            page: 1-indexed page number (default 1).
            page_size: Number of items per page (default 20).
            search: Search string matching email or profile full_name (case-insensitive).
            is_active: Filter by account active status if provided.
            plan_code: Filter by current subscription plan code if provided.
            role_name: Filter by assigned RBAC role name (e.g. 'student') if provided.

        Returns:
            Tuple of (list_of_users_for_page, total_matching_user_count).
        """
        has_search = bool(search and search.strip())
        if has_search:
            stmt = select(User).options(
                contains_eager(User.profile), selectinload(User.roles)
            )
        else:
            stmt = select(User).options(
                joinedload(User.profile), selectinload(User.roles)
            )
        count_stmt = select(func.count(func.distinct(User.id)))

        if role_name and role_name.strip():
            stmt = stmt.join(User.roles).where(func.lower(Role.name) == role_name.strip().lower())
            count_stmt = count_stmt.join(User.roles).where(func.lower(Role.name) == role_name.strip().lower())

        if has_search and search is not None:
            pattern = f"%{search.strip()}%"
            stmt = stmt.outerjoin(User.profile).where(
                or_(
                    User.email.ilike(pattern),
                    UserProfile.full_name.ilike(pattern),
                )
            )
            count_stmt = count_stmt.outerjoin(User.profile).where(
                or_(
                    User.email.ilike(pattern),
                    UserProfile.full_name.ilike(pattern),
                )
            )

        if is_active is not None:
            stmt = stmt.where(User.is_active == is_active)
            count_stmt = count_stmt.where(User.is_active == is_active)

        if plan_code and plan_code.strip():
            stmt = stmt.where(User.current_plan_code == plan_code.strip().lower())
            count_stmt = count_stmt.where(User.current_plan_code == plan_code.strip().lower())

        total_res = await self.session.execute(count_stmt)
        total_count = int(total_res.scalar_one() or 0)

        offset = max(0, (page - 1) * page_size)
        stmt = stmt.order_by(User.created_at.desc()).offset(offset).limit(page_size)

        result = await self.session.execute(stmt)
        users = list(result.scalars().all())
        return users, total_count

    async def update_user_status(
        self,
        user_id: uuid.UUID,
        is_active: bool,
    ) -> User | None:
        """Update active status for a user account."""
        stmt = (
            select(User)
            .options(joinedload(User.profile), selectinload(User.roles))
            .where(User.id == user_id)
        )
        result = await self.session.execute(stmt)
        user = result.scalar_one_or_none()
        if not user:
            return None

        user.is_active = is_active
        user.updated_at = datetime.now(UTC)
        await self.session.flush()
        await invalidate_cached_auth_user(user_id)
        return user

    async def get_active_users_count(self) -> int:
        """Fetch total active user accounts count across the system."""
        stmt = select(func.count(User.id)).where(User.is_active.is_(True))
        result = await self.session.execute(stmt)
        return int(result.scalar_one() or 0)

    async def get_total_users_count(self) -> int:
        """Fetch total registered user accounts count across the system."""
        stmt = select(func.count(User.id))
        result = await self.session.execute(stmt)
        return int(result.scalar_one() or 0)

    async def get_user_counts(self) -> tuple[int, int]:
        """Fetch (total_users, active_users) in a single SQL query."""
        if not hasattr(self, "session"):
            total = await self.get_total_users_count()
            active = await self.get_active_users_count()
            return total, active
        stmt = select(
            func.count(User.id).label("total_users"),
            func.count(User.id).filter(User.is_active.is_(True)).label("active_users"),
        )
        row = (await self.session.execute(stmt)).one()
        return int(row.total_users or 0), int(row.active_users or 0)



def get_user_repo(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> UserRepository:
    """FastAPI dependency provider for UserRepository with an active database session."""
    return UserRepository(session)

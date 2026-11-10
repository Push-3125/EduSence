"""Application settings and configuration management via Pydantic Settings."""

from functools import lru_cache
from typing import Any, Self

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized application settings loaded from environment variables."""

    # Application
    app_name: str = Field(default="EduSense API", alias="APP_NAME")
    app_env: str = Field(default="development", alias="APP_ENV")
    debug: bool = Field(default=True, alias="DEBUG")
    api_v1_prefix: str = Field(default="/api/v1", alias="API_V1_PREFIX")
    secret_key: str = Field(
        default="edusense-dev-secret-key-change-in-production-min32chars",
        alias="SECRET_KEY",
    )
    algorithm: str = Field(default="HS256", alias="ALGORITHM")
    access_token_expire_minutes: int = Field(default=15, alias="ACCESS_TOKEN_EXPIRE_MINUTES")
    refresh_token_expire_days: int = Field(default=7, alias="REFRESH_TOKEN_EXPIRE_DAYS")
    password_reset_token_expire_hours: int = Field(
        default=1, alias="PASSWORD_RESET_TOKEN_EXPIRE_HOURS"
    )
    frontend_base_url: str = Field(
        default="http://localhost:5173", alias="FRONTEND_BASE_URL"
    )
    forwarded_allow_ips: str = Field(
        default="127.0.0.1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16", alias="FORWARDED_ALLOW_IPS"
    )

    # CORS
    cors_origins: list[str] | str = Field(
        default=["http://localhost:5173", "http://127.0.0.1:5173"],
        alias="CORS_ORIGINS",
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Any) -> list[str]:
        if isinstance(v, str):
            return [i.strip() for i in v.split(",") if i.strip()]
        if isinstance(v, list):
            return [str(i).strip() for i in v if str(i).strip()]
        return []

    # PostgreSQL Database (pgvector enabled)
    postgres_host: str = Field(default="localhost", alias="POSTGRES_HOST")
    postgres_port: int = Field(default=5432, alias="POSTGRES_PORT")
    postgres_db: str = Field(default="edusense_db", alias="POSTGRES_DB")
    postgres_user: str = Field(default="edusense_user", alias="POSTGRES_USER")
    postgres_password: str = Field(default="edusense_dev_password", alias="POSTGRES_PASSWORD")
    database_url: str = Field(
        default="postgresql+asyncpg://edusense_user:edusense_dev_password@localhost:5432/edusense_db",
        alias="DATABASE_URL",
    )
    database_pool_size: int = Field(default=10, alias="DATABASE_POOL_SIZE")
    database_max_overflow: int = Field(default=20, alias="DATABASE_MAX_OVERFLOW")
    database_pool_timeout: int = Field(default=30, alias="DATABASE_POOL_TIMEOUT")
    database_pool_recycle: int = Field(default=1800, alias="DATABASE_POOL_RECYCLE")
    database_echo: bool = Field(default=False, alias="DATABASE_ECHO")

    # Redis Cache & Broker
    redis_host: str = Field(default="localhost", alias="REDIS_HOST")
    redis_port: int = Field(default=6379, alias="REDIS_PORT")
    redis_db: int = Field(default=0, alias="REDIS_DB")
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")

    # Practice & Async Grading
    practice_stale_grading_timeout_minutes: int = Field(
        default=15, alias="PRACTICE_STALE_GRADING_TIMEOUT_MINUTES"
    )

    # MinIO Object Storage
    minio_endpoint: str = Field(default="localhost:9000", alias="MINIO_ENDPOINT")
    minio_public_endpoint: str | None = Field(default=None, alias="MINIO_PUBLIC_ENDPOINT")
    minio_access_key: str = Field(default="minioadmin", alias="MINIO_ACCESS_KEY")
    minio_secret_key: str = Field(default="minioadmin", alias="MINIO_SECRET_KEY")
    minio_bucket_name: str = Field(default="edusense-documents", alias="MINIO_BUCKET_NAME")
    minio_secure: bool = Field(default=False, alias="MINIO_SECURE")

    # Gemini AI Model Configuration
    gemini_api_key: str | None = Field(default=None, alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-3.8-flash", alias="GEMINI_MODEL")
    gemini_embedding_model: str = Field(default="gemini-embedding-2", alias="GEMINI_EMBEDDING_MODEL")
    gemini_embedding_dimension: int = Field(default=768, alias="GEMINI_EMBEDDING_DIMENSION")
    enable_gemini_ocr: bool = Field(default=False, alias="ENABLE_GEMINI_OCR")

    # Google OAuth2 Social Login
    google_client_id: str | None = Field(default=None, alias="GOOGLE_CLIENT_ID")
    google_client_secret: str | None = Field(default=None, alias="GOOGLE_CLIENT_SECRET")
    google_redirect_uri: str = Field(
        default="http://localhost:8000/api/v1/auth/google/callback",
        alias="GOOGLE_REDIRECT_URI",
    )

    # SePay Payment Gateway Integration (VietQR)
    payments_enabled: bool = Field(default=False, alias="PAYMENTS_ENABLED")
    sepay_api_key: str | None = Field(default=None, alias="SEPAY_API_KEY")
    allow_insecure_webhook: bool = Field(default=False, alias="ALLOW_INSECURE_WEBHOOK")
    sepay_account_number: str = Field(default="0123456789", alias="SEPAY_ACCOUNT_NUMBER")
    sepay_bank_name: str = Field(default="MBBank", alias="SEPAY_BANK_NAME")
    payment_expired_grace_days: int = Field(default=7, alias="PAYMENT_EXPIRED_GRACE_DAYS")
    webhook_event_lock_timeout_seconds: int = Field(default=300, alias="WEBHOOK_EVENT_LOCK_TIMEOUT_SECONDS")
    admin_alert_email: str = Field(default="", alias="ADMIN_ALERT_EMAIL")

    # Email / SMTP Configuration
    smtp_host: str = Field(default="localhost", alias="SMTP_HOST")
    smtp_port: int = Field(default=587, alias="SMTP_PORT")
    smtp_user: str | None = Field(default=None, alias="SMTP_USER")
    smtp_password: str | None = Field(default=None, alias="SMTP_PASSWORD")
    smtp_from_email: str = Field(default="noreply@edusense.edu.vn", alias="SMTP_FROM_EMAIL")
    smtp_from_name: str = Field(default="EduSense", alias="SMTP_FROM_NAME")
    smtp_tls: bool = Field(default=True, alias="SMTP_TLS")
    smtp_timeout: int = Field(default=10, alias="SMTP_TIMEOUT")

    @model_validator(mode="after")
    def enforce_production_security(self) -> Self:
        """Enforce strict security invariants for any environment outside local development/test."""
        normalized_env = self.app_env.strip().lower()
        dev_environments = {"development", "dev", "test", "local"}
        if normalized_env not in dev_environments:
            self.debug = False
            weak_keys = {
                "edusense-dev-secret-key-change-in-production-min32chars",
                "change-this-to-a-secure-random-secret-key-at-least-32-chars-long",
            }
            if len(self.secret_key.strip()) < 32 or self.secret_key.strip() in weak_keys:
                raise ValueError(
                    f"Production security error: SECRET_KEY must be a strong custom secret "
                    f"of at least 32 characters when APP_ENV='{self.app_env}'."
                )
            if not self.sepay_api_key or not self.sepay_api_key.strip():
                raise ValueError(
                    f"Production security error: SEPAY_API_KEY must be configured when APP_ENV='{self.app_env}'."
                )
            if not self.sepay_account_number or self.sepay_account_number.strip() in ("", "0123456789"):
                raise ValueError(
                    f"Production security error: SEPAY_ACCOUNT_NUMBER must be configured with a real bank account when APP_ENV='{self.app_env}'."
                )
            if self.allow_insecure_webhook:
                raise ValueError(
                    f"Production security error: ALLOW_INSECURE_WEBHOOK must NOT be True when APP_ENV='{self.app_env}'."
                )
            if self.forwarded_allow_ips.strip() == "*":
                raise ValueError(
                    f"Production security error: FORWARDED_ALLOW_IPS must NOT be '*' when APP_ENV='{self.app_env}'."
                )
        return self

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env", "backend/.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        populate_by_name=True,
    )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings singleton."""
    return Settings()


settings: Settings = get_settings()

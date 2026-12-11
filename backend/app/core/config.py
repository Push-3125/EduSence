"""Application settings and configuration management via Pydantic Settings."""

import json
import os
from functools import lru_cache
from typing import Annotated, Any, Self
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Known dev defaults and template placeholders that must never be used in production.
PLACEHOLDER_SECRET_VALUES: frozenset[str] = frozenset(
    {
        "",
        "changeme",
        "change-me",
        "password",
        "admin",
        "admin123",
        "123456",
        "secret123!",
        "minioadmin",
        "edusense_dev_password",
        "edusense-dev-secret-key-change-in-production-min32chars",
        "change-this-to-a-secure-random-secret-key-at-least-32-chars-long",
        "edusense-internal-dev-token-change-in-prod",
        "your-sepay-api-key-here",
        "your-demo-admin-password",
        "your-demo-student-password",
        "change-me-demo-admin-password",
        "change-me-demo-student-password",
    }
)


class Settings(BaseSettings):
    """Centralized application settings loaded from environment variables."""

    # Application
    app_name: str = Field(default="EduSense API", alias="APP_NAME")
    app_env: str = Field(default="development", alias="APP_ENV")
    debug: bool = Field(default=True, alias="DEBUG")
    enable_app_gzip: bool = Field(default=True, alias="ENABLE_APP_GZIP")
    seed_demo_data: bool | None = Field(default=None, alias="SEED_DEMO_DATA")
    demo_admin_password: str = Field(default="", alias="DEMO_ADMIN_PASSWORD")
    demo_student_password: str = Field(default="", alias="DEMO_STUDENT_PASSWORD")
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

    # Auth Rate Limiting (NAT-safe defaults; configurable via env — A4 / V-RL-2)
    auth_login_max_failures_per_email: int = Field(default=5, alias="AUTH_LOGIN_MAX_FAILURES_PER_EMAIL")
    auth_login_max_failures_per_ip: int = Field(default=50, alias="AUTH_LOGIN_MAX_FAILURES_PER_IP")
    auth_login_window_seconds: int = Field(default=900, alias="AUTH_LOGIN_WINDOW_SECONDS")
    auth_register_max_per_ip: int = Field(default=20, alias="AUTH_REGISTER_MAX_PER_IP")
    auth_register_max_per_email: int = Field(default=5, alias="AUTH_REGISTER_MAX_PER_EMAIL")
    auth_register_window_seconds: int = Field(default=3600, alias="AUTH_REGISTER_WINDOW_SECONDS")
    auth_pwd_reset_req_max_per_ip: int = Field(default=20, alias="AUTH_PWD_RESET_REQ_MAX_PER_IP")
    auth_pwd_reset_req_max_per_email: int = Field(default=3, alias="AUTH_PWD_RESET_REQ_MAX_PER_EMAIL")
    auth_pwd_reset_req_window_seconds: int = Field(default=3600, alias="AUTH_PWD_RESET_REQ_WINDOW_SECONDS")
    auth_pwd_reset_confirm_max_per_ip: int = Field(default=20, alias="AUTH_PWD_RESET_CONFIRM_MAX_PER_IP")
    auth_pwd_reset_confirm_max_per_email: int = Field(default=5, alias="AUTH_PWD_RESET_CONFIRM_MAX_PER_EMAIL")
    auth_pwd_reset_confirm_window_seconds: int = Field(default=900, alias="AUTH_PWD_RESET_CONFIRM_WINDOW_SECONDS")
    auth_verify_otp_max_per_ip: int = Field(default=20, alias="AUTH_VERIFY_OTP_MAX_PER_IP")
    auth_verify_otp_max_per_email: int = Field(default=5, alias="AUTH_VERIFY_OTP_MAX_PER_EMAIL")
    auth_verify_otp_window_seconds: int = Field(default=900, alias="AUTH_VERIFY_OTP_WINDOW_SECONDS")

    # API Rate Limiting (C3: fixed-window 60s atomic Lua counters)
    rate_limit_enforce: bool = Field(default=True, alias="RATE_LIMIT_ENFORCE")
    rate_limit_window_seconds: int = Field(default=60, alias="RATE_LIMIT_WINDOW_SECONDS")
    rate_limit_general_per_min: int = Field(default=300, alias="RATE_LIMIT_GENERAL_PER_MIN")
    rate_limit_anon_ip_per_min: int = Field(default=600, alias="RATE_LIMIT_ANON_IP_PER_MIN")
    rate_limit_ai_burst_free_per_min: int = Field(
        default=12, alias="RATE_LIMIT_AI_BURST_FREE_PER_MIN"
    )
    rate_limit_ai_burst_pro_per_min: int = Field(
        default=30, alias="RATE_LIMIT_AI_BURST_PRO_PER_MIN"
    )
    rate_limit_heavy_io_per_min: int = Field(default=20, alias="RATE_LIMIT_HEAVY_IO_PER_MIN")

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
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")

    # Practice & Async Grading
    practice_stale_grading_timeout_minutes: int = Field(
        default=15, alias="PRACTICE_STALE_GRADING_TIMEOUT_MINUTES"
    )

    # Isolated AI Service (Internal REST + Service Token)
    ai_service_url: str = Field(
        default="http://ai-service:8001", alias="AI_SERVICE_URL"
    )
    internal_ai_service_token: str = Field(
        default="edusense-internal-dev-token-change-in-prod",
        alias="INTERNAL_AI_SERVICE_TOKEN",
    )
    ai_service_timeout_seconds: float = Field(
        default=90.0, alias="AI_SERVICE_TIMEOUT_SECONDS"
    )

    # C4 Level 4 Document Processing & Async Thresholds
    stuck_task_timeout_minutes: int = Field(
        default=15, alias="STUCK_TASK_TIMEOUT_MINUTES"
    )
    embedding_upsert_batch_size: int = Field(
        default=16, alias="EMBEDDING_UPSERT_BATCH_SIZE"
    )
    auto_async_char_threshold: int = Field(
        default=15000, alias="AUTO_ASYNC_CHAR_THRESHOLD"
    )
    log_format: str = Field(default="json", alias="LOG_FORMAT")

    # MinIO Object Storage
    minio_endpoint: str = Field(default="localhost:9000", alias="MINIO_ENDPOINT")
    minio_public_endpoint: str | None = Field(default=None, alias="MINIO_PUBLIC_ENDPOINT")
    minio_access_key: str = Field(default="minioadmin", alias="MINIO_ACCESS_KEY")
    minio_secret_key: str = Field(default="minioadmin", alias="MINIO_SECRET_KEY")
    minio_bucket_name: str = Field(default="edusense-documents", alias="MINIO_BUCKET_NAME")
    minio_secure: bool = Field(default=False, alias="MINIO_SECURE")

    # Document Extraction & Limits (YC 2)
    max_pdf_pages: int = Field(default=500, alias="MAX_PDF_PAGES")
    max_document_size_mb: int = Field(default=50, alias="MAX_DOCUMENT_SIZE_MB")
    max_document_pages: int = Field(default=500, alias="MAX_DOCUMENT_PAGES")
    max_scan_ocr_pages: int = Field(default=30, alias="MAX_SCAN_OCR_PAGES")

    # Shared Dense Embedding Configuration (YC 6, 7)
    embedding_provider: str = Field(default="local_dense", alias="EMBEDDING_PROVIDER")
    embedding_model: str = Field(
        default="intfloat/multilingual-e5-small", alias="EMBEDDING_MODEL"
    )
    embedding_dimension: int = Field(default=384, alias="EMBEDDING_DIMENSION")
    hybrid_bm25_enabled: bool = Field(default=True, alias="HYBRID_BM25_ENABLED")
    rag_vector_candidate_limit: int = Field(
        default=60, ge=10, le=500, alias="RAG_VECTOR_CANDIDATE_LIMIT"
    )
    rag_lexical_candidate_limit: int = Field(
        default=150, ge=30, le=1000, alias="RAG_LEXICAL_CANDIDATE_LIMIT"
    )
    fastembed_cache_path: str = Field(
        default="/app/.fastembed_cache", alias="FASTEMBED_CACHE_PATH"
    )
    fastembed_threads: int = Field(default=1, alias="FASTEMBED_THREADS")
    celery_max_tasks_per_child: int = Field(default=100, alias="CELERY_MAX_TASKS_PER_CHILD")
    celery_max_memory_per_child_kb: int | None = Field(
        default=None, alias="CELERY_MAX_MEMORY_PER_CHILD_KB"
    )

    # Token Budget & Cost Control (YC 3 / Pro 99k: Free 15k, Pro 80k)
    daily_user_token_budget: int = Field(default=15000, alias="DAILY_USER_TOKEN_BUDGET")
    pro_daily_token_budget: int = Field(default=80000, alias="PRO_DAILY_TOKEN_BUDGET")
    max_input_tokens_summary: int = Field(default=6000, alias="MAX_INPUT_TOKENS_SUMMARY")
    max_input_tokens_question_gen: int = Field(default=4000, alias="MAX_INPUT_TOKENS_QUESTION_GEN")
    max_input_tokens_grading: int = Field(default=3000, alias="MAX_INPUT_TOKENS_GRADING")
    max_input_tokens_chat: int = Field(default=4000, alias="MAX_INPUT_TOKENS_CHAT")
    max_input_tokens_clo_extract: int = Field(default=4000, alias="MAX_INPUT_TOKENS_CLO_EXTRACT")
    max_output_tokens_summary: int = Field(default=2500, alias="MAX_OUTPUT_TOKENS_SUMMARY")
    max_output_tokens_question_gen: int = Field(default=3000, alias="MAX_OUTPUT_TOKENS_QUESTION_GEN")
    max_output_tokens_grading: int = Field(default=1500, alias="MAX_OUTPUT_TOKENS_GRADING")
    max_output_tokens_chat: int = Field(default=2000, alias="MAX_OUTPUT_TOKENS_CHAT")
    max_output_tokens_clo_extract: int = Field(default=1500, alias="MAX_OUTPUT_TOKENS_CLO_EXTRACT")

    # Confidence & Semantic Grading Thresholds (YC 6, 7, 8)
    confidence_high_threshold: float = Field(default=0.75, alias="CONFIDENCE_HIGH_THRESHOLD")
    confidence_medium_threshold: float = Field(default=0.50, alias="CONFIDENCE_MEDIUM_THRESHOLD")
    rag_chat_abstain_threshold: float = Field(default=0.35, alias="RAG_CHAT_ABSTAIN_THRESHOLD")
    grading_semantic_high_threshold: float = Field(
        default=0.82, alias="GRADING_SEMANTIC_HIGH_THRESHOLD"
    )
    grading_semantic_low_threshold: float = Field(
        default=0.45, alias="GRADING_SEMANTIC_LOW_THRESHOLD"
    )

    # Weakness & Question Deduplication Thresholds (YC 9, 11)
    weakness_score_threshold: float = Field(default=0.60, alias="WEAKNESS_SCORE_THRESHOLD")
    weakness_recovery_threshold: float = Field(default=0.75, alias="WEAKNESS_RECOVERY_THRESHOLD")
    weakness_min_questions: int = Field(default=3, alias="WEAKNESS_MIN_QUESTIONS")
    question_dedup_similarity_threshold: float = Field(
        default=0.88, alias="QUESTION_DEDUP_SIMILARITY_THRESHOLD"
    )

    # Local Ollama & Circuit Breaker / Cloud Timeout (YC 3, 12, 13)
    ollama_enabled: bool = Field(default=False, alias="OLLAMA_ENABLED")
    ollama_base_url: str = Field(
        default="http://host.docker.internal:11434", alias="OLLAMA_BASE_URL"
    )
    ollama_model: str = Field(default="qwen2.5:3b", alias="OLLAMA_MODEL")
    ollama_timeout_seconds: int = Field(default=75, alias="OLLAMA_TIMEOUT_SECONDS")
    ollama_max_concurrency: int = Field(default=2, alias="OLLAMA_MAX_CONCURRENCY")
    ollama_prompt_max_input_tokens: int = Field(
        default=2000, alias="OLLAMA_PROMPT_MAX_INPUT_TOKENS"
    )
    ollama_system_max_tokens: int = Field(
        default=500, alias="OLLAMA_SYSTEM_MAX_TOKENS"
    )
    cloud_llm_timeout_seconds: float = Field(
        default=20.0, alias="CLOUD_LLM_TIMEOUT_SECONDS"
    )
    circuit_breaker_failure_threshold: int = Field(
        default=3, alias="CIRCUIT_BREAKER_FAILURE_THRESHOLD"
    )
    circuit_breaker_recovery_seconds: int = Field(
        default=180, alias="CIRCUIT_BREAKER_RECOVERY_SECONDS"
    )

    # Gemini AI Model Configuration
    gemini_api_key: str | None = Field(default=None, alias="GEMINI_API_KEY")
    gemini_api_keys: Annotated[list[str], NoDecode] = Field(
        default_factory=list,
        alias="GEMINI_API_KEYS",
    )
    gemini_model: str = Field(default="gemini-3.8-flash", alias="GEMINI_MODEL")
    gemini_fallback_models: Annotated[list[str], NoDecode] = Field(
        default=["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.6-flash"],
        alias="GEMINI_FALLBACK_MODELS",
    )
    gemini_embedding_model: str = Field(default="gemini-embedding-2", alias="GEMINI_EMBEDDING_MODEL")
    enable_gemini_ocr: bool = Field(default=False, alias="ENABLE_GEMINI_OCR")

    # Primary Generation Provider ('deepseek' or 'gemini'; embeddings always use Gemini)
    llm_primary_provider: str = Field(default="deepseek", alias="LLM_PRIMARY_PROVIDER")

    # DeepSeek AI Provider
    deepseek_enabled: bool = Field(default=True, alias="DEEPSEEK_ENABLED")
    deepseek_api_key: str | None = Field(default=None, alias="DEEPSEEK_API_KEY")
    deepseek_base_url: str = Field(default="https://api.deepseek.com", alias="DEEPSEEK_BASE_URL")
    deepseek_model: str = Field(default="deepseek-flash", alias="DEEPSEEK_MODEL")

    # Jev AI Provider (RAG relevance filtering & rubric grading)
    jev_enabled: bool = Field(default=False, alias="JEV_ENABLED")
    jev_api_key: str | None = Field(default=None, alias="JEV_API_KEY")
    jev_base_url: str = Field(default="https://jevmodel.org/v1/systemone", alias="JEV_BASE_URL")
    jev_timeout_seconds: float = Field(default=15.0, alias="JEV_TIMEOUT_SECONDS")
    jev_relevance_threshold: float = Field(default=0.60, alias="JEV_RELEVANCE_THRESHOLD")
    jev_high_confidence_threshold: float = Field(
        default=0.85, alias="JEV_HIGH_CONFIDENCE_THRESHOLD"
    )
    jev_low_confidence_threshold: float = Field(
        default=0.60, alias="JEV_LOW_CONFIDENCE_THRESHOLD"
    )

    # Daily Question Generation Rate Limits (Task 3.2)
    free_daily_question_gen_limit: int = Field(
        default=5, alias="FREE_DAILY_QUESTION_GEN_LIMIT"
    )
    pro_daily_question_gen_limit: int = Field(
        default=50, alias="PRO_DAILY_QUESTION_GEN_LIMIT"
    )

    # NotebookLM Fallback Provider Configuration (Task 4.1)
    notebooklm_fallback_enabled: bool = Field(
        default=True, alias="NOTEBOOKLM_FALLBACK_ENABLED"
    )
    notebooklm_encryption_key: str | None = Field(
        default=None, alias="NOTEBOOKLM_ENCRYPTION_KEY"
    )
    notebooklm_encrypted_session: str | None = Field(
        default=None, alias="NOTEBOOKLM_ENCRYPTED_SESSION"
    )
    notebooklm_circuit_breaker_timeout_seconds: int = Field(
        default=240, alias="NOTEBOOKLM_CIRCUIT_BREAKER_TIMEOUT_SECONDS"
    )

    @field_validator("gemini_api_keys", "gemini_fallback_models", mode="before")
    @classmethod
    def assemble_gemini_list_fields(cls, v: Any) -> list[str]:
        if v is None:
            return []
        if isinstance(v, str):
            stripped = v.strip()
            if not stripped:
                return []
            if stripped.startswith("[") and stripped.endswith("]"):
                try:
                    parsed = json.loads(stripped)
                    if isinstance(parsed, list):
                        return [str(i).strip() for i in parsed if str(i).strip()]
                except json.JSONDecodeError:
                    pass
            return [i.strip() for i in stripped.split(",") if i.strip()]
        if isinstance(v, (list, tuple, set)):
            return [str(i).strip() for i in v if str(i).strip()]
        return []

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
    sepay_webhook_secret: str | None = Field(default=None, alias="SEPAY_WEBHOOK_SECRET")
    sepay_hmac_tolerance_seconds: int = Field(default=300, alias="SEPAY_HMAC_TOLERANCE_SECONDS")
    sepay_api_token: str | None = Field(default=None, alias="SEPAY_API_TOKEN")
    sepay_api_base_url: str = Field(
        default="https://userapi.sepay.vn/v2", alias="SEPAY_API_BASE_URL"
    )
    sepay_qr_base_url: str = Field(
        default="https://vietqr.app/img", alias="SEPAY_QR_BASE_URL"
    )
    sepay_qr_template: str = Field(default="compact", alias="SEPAY_QR_TEMPLATE")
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
    def normalize_gemini_settings(self) -> Self:
        """Merge legacy GEMINI_API_KEY into GEMINI_API_KEYS and deduplicate preserving order."""
        merged_keys: list[str] = []
        seen_keys: set[str] = set()
        for raw_key in self.gemini_api_keys:
            cleaned = raw_key.strip()
            if cleaned and cleaned not in seen_keys:
                seen_keys.add(cleaned)
                merged_keys.append(cleaned)
        if self.gemini_api_key:
            cleaned_single = self.gemini_api_key.strip()
            if cleaned_single and cleaned_single not in seen_keys:
                seen_keys.add(cleaned_single)
                merged_keys.append(cleaned_single)
        self.gemini_api_keys = merged_keys

        dedup_models: list[str] = []
        seen_models: set[str] = set()
        for raw_model in self.gemini_fallback_models:
            cleaned_model = raw_model.strip()
            if cleaned_model and cleaned_model not in seen_models:
                seen_models.add(cleaned_model)
                dedup_models.append(cleaned_model)
        self.gemini_fallback_models = dedup_models
        return self

    @model_validator(mode="after")
    def enforce_production_security(self) -> Self:
        """Enforce strict fail-fast security invariants outside local development/test."""
        normalized_env = self.app_env.strip().lower()
        dev_environments = {"development", "dev", "test", "local"}
        if normalized_env not in dev_environments:
            if (
                len(self.secret_key.strip()) < 32
                or self.secret_key.strip().lower() in PLACEHOLDER_SECRET_VALUES
            ):
                raise ValueError(
                    f"Production security error: SECRET_KEY must be a strong custom secret "
                    f"of at least 32 characters when APP_ENV='{self.app_env}'."
                )

            sepay_key_clean = (self.sepay_api_key or "").strip()
            sepay_secret_clean = (self.sepay_webhook_secret or "").strip()
            has_valid_sepay_key = bool(
                sepay_key_clean and sepay_key_clean.lower() not in PLACEHOLDER_SECRET_VALUES
            )
            has_valid_sepay_secret = bool(
                sepay_secret_clean and sepay_secret_clean.lower() not in PLACEHOLDER_SECRET_VALUES
            )
            if not (has_valid_sepay_key or has_valid_sepay_secret):
                raise ValueError(
                    f"Production security error: SEPAY_API_KEY must be configured when APP_ENV='{self.app_env}'."
                )
            if not self.sepay_account_number or self.sepay_account_number.strip() in ("", "0123456789"):
                raise ValueError(
                    f"Production security error: SEPAY_ACCOUNT_NUMBER must be configured with a real bank account when APP_ENV='{self.app_env}'."  # noqa: E501
                )
            if self.allow_insecure_webhook:
                raise ValueError(
                    f"Production security error: ALLOW_INSECURE_WEBHOOK must NOT be True when APP_ENV='{self.app_env}'."
                )
            if self.forwarded_allow_ips.strip() == "*":
                raise ValueError(
                    f"Production security error: FORWARDED_ALLOW_IPS must NOT be '*' when APP_ENV='{self.app_env}'."
                )
            if self.debug:
                raise ValueError(
                    f"Production security error: DEBUG must NOT be True when APP_ENV='{self.app_env}'."
                )

            internal_token = self.internal_ai_service_token.strip()
            if len(internal_token) < 32 or internal_token.lower() in PLACEHOLDER_SECRET_VALUES:
                raise ValueError(
                    f"Production security error: INTERNAL_AI_SERVICE_TOKEN must be a strong custom secret "
                    f"of at least 32 characters when APP_ENV='{self.app_env}'."
                )

            if self.minio_access_key.strip().lower() in PLACEHOLDER_SECRET_VALUES:
                raise ValueError(
                    f"Production security error: MINIO_ACCESS_KEY must not use a default or placeholder value "
                    f"when APP_ENV='{self.app_env}'."
                )
            if self.minio_secret_key.strip().lower() in PLACEHOLDER_SECRET_VALUES:
                raise ValueError(
                    f"Production security error: MINIO_SECRET_KEY must not use a default or placeholder value "
                    f"when APP_ENV='{self.app_env}'."
                )

            db_password = (urlsplit(self.database_url).password or "").strip()
            if db_password.lower() in PLACEHOLDER_SECRET_VALUES:
                raise ValueError(
                    f"Production security error: DATABASE_URL password must not use a default or placeholder value "
                    f"when APP_ENV='{self.app_env}'."
                )

            origins = self.cors_origins if isinstance(self.cors_origins, list) else [str(self.cors_origins)]
            if any(o.strip() == "*" for o in origins):
                raise ValueError(
                    f"Production security error: CORS_ORIGINS must not contain '*' when APP_ENV='{self.app_env}'."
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


def is_test_env() -> bool:
    """Return True when running inside pytest or APP_ENV='test'."""
    return settings.app_env == "test" or "PYTEST_CURRENT_TEST" in os.environ

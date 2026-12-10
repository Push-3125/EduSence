"""Security tests for application configuration and environment enforcement."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.lifespan import lifespan


def test_config_production_requires_strong_secret_and_sepay_key() -> None:
    """Verifies that in production mode, missing or weak keys raise ValidationError."""
    # 1. Production with weak default secret key is rejected
    with pytest.raises(ValidationError) as exc_secret:
        Settings(
            APP_ENV="production",
            SECRET_KEY="edusense-dev-secret-key-change-in-production-min32chars",
            SEPAY_API_KEY="valid-sepay-api-key",
            SEPAY_ACCOUNT_NUMBER="9876543210",
        )
    assert "SECRET_KEY must be a strong custom secret" in str(exc_secret.value)

    # 2. Production with secret key shorter than 32 characters is rejected
    with pytest.raises(ValidationError) as exc_short:
        Settings(
            APP_ENV="production",
            SECRET_KEY="short-key-under-32-chars",
            SEPAY_API_KEY="valid-sepay-api-key",
            SEPAY_ACCOUNT_NUMBER="9876543210",
        )
    assert "SECRET_KEY must be a strong custom secret" in str(exc_short.value)

    # 3. Production with missing SEPAY_API_KEY is rejected
    with pytest.raises(ValidationError) as exc_sepay:
        Settings(
            APP_ENV="production",
            SECRET_KEY="a-very-strong-production-secret-key-32-chars-long",
            SEPAY_API_KEY="",
            SEPAY_ACCOUNT_NUMBER="9876543210",
        )
    assert "SEPAY_API_KEY must be configured when APP_ENV='production'" in str(exc_sepay.value)

    # 4. Production with dummy or empty SEPAY_ACCOUNT_NUMBER is rejected
    with pytest.raises(ValidationError) as exc_dummy_acc:
        Settings(
            APP_ENV="production",
            SECRET_KEY="a-very-strong-production-secret-key-32-chars-long",
            SEPAY_API_KEY="valid-sepay-key-12345",
            SEPAY_ACCOUNT_NUMBER="0123456789",
        )
    assert "SEPAY_ACCOUNT_NUMBER must be configured" in str(exc_dummy_acc.value)

    with pytest.raises(ValidationError) as exc_empty_acc:
        Settings(
            APP_ENV="production",
            SECRET_KEY="a-very-strong-production-secret-key-32-chars-long",
            SEPAY_API_KEY="valid-sepay-key-12345",
            SEPAY_ACCOUNT_NUMBER="",
        )
    assert "SEPAY_ACCOUNT_NUMBER must be configured" in str(exc_empty_acc.value)

    # 5. Valid production settings succeed, default PAYMENTS_ENABLED is False, and DEBUG=True is rejected
    with pytest.raises(ValidationError) as exc_debug:
        Settings(
            _env_file=None,
            APP_ENV="production",
            SECRET_KEY="a-very-strong-production-secret-key-32-chars-long",
            INTERNAL_AI_SERVICE_TOKEN="a-very-strong-internal-service-token-32-chars-long",
            DATABASE_URL="postgresql+asyncpg://prod_user:Str0ngProdDbPass_2026!@postgres:5432/edusense_db",
            MINIO_ACCESS_KEY="prod-minio-access-key",
            MINIO_SECRET_KEY="prod-minio-secret-key-strong",
            SEPAY_API_KEY="valid-sepay-key-12345",
            SEPAY_ACCOUNT_NUMBER="9876543210",
            DEBUG=True,
        )
    assert "DEBUG must NOT be True" in str(exc_debug.value)

    prod = Settings(
        _env_file=None,
        APP_ENV="production",
        SECRET_KEY="a-very-strong-production-secret-key-32-chars-long",
        INTERNAL_AI_SERVICE_TOKEN="a-very-strong-internal-service-token-32-chars-long",
        DATABASE_URL="postgresql+asyncpg://prod_user:Str0ngProdDbPass_2026!@postgres:5432/edusense_db",
        MINIO_ACCESS_KEY="prod-minio-access-key",
        MINIO_SECRET_KEY="prod-minio-secret-key-strong",
        SEPAY_API_KEY="valid-sepay-key-12345",
        SEPAY_ACCOUNT_NUMBER="9876543210",
        DEBUG=False,
    )
    assert prod.debug is False
    assert prod.app_env == "production"
    assert prod.allow_insecure_webhook is False
    assert prod.payments_enabled is False


def test_config_allow_insecure_webhook_rejected_in_production_and_staging() -> None:
    """Verifies that ALLOW_INSECURE_WEBHOOK=True raises ValidationError outside dev environments."""
    # 1. Production with allow_insecure_webhook=True raises ValidationError
    with pytest.raises(ValidationError) as exc_prod:
        Settings(
            APP_ENV="production",
            SECRET_KEY="a-very-strong-production-secret-key-32-chars-long",
            SEPAY_API_KEY="valid-sepay-key-12345",
            SEPAY_ACCOUNT_NUMBER="9876543210",
            ALLOW_INSECURE_WEBHOOK=True,
        )
    assert "ALLOW_INSECURE_WEBHOOK must NOT be True when APP_ENV='production'" in str(exc_prod.value)

    # 2. Staging with allow_insecure_webhook=True raises ValidationError
    with pytest.raises(ValidationError) as exc_staging:
        Settings(
            APP_ENV="staging",
            SECRET_KEY="a-very-strong-staging-secret-key-32-chars-long",
            SEPAY_API_KEY="valid-sepay-key-12345",
            SEPAY_ACCOUNT_NUMBER="9876543210",
            ALLOW_INSECURE_WEBHOOK=True,
        )
    assert "ALLOW_INSECURE_WEBHOOK must NOT be True when APP_ENV='staging'" in str(exc_staging.value)

    # 3. Unrecognized/typo environment with allow_insecure_webhook=True raises ValidationError
    with pytest.raises(ValidationError) as exc_custom:
        Settings(
            APP_ENV="custom_cloud",
            SECRET_KEY="a-very-strong-staging-secret-key-32-chars-long",
            SEPAY_API_KEY="valid-sepay-key-12345",
            SEPAY_ACCOUNT_NUMBER="9876543210",
            ALLOW_INSECURE_WEBHOOK=True,
        )
    assert "ALLOW_INSECURE_WEBHOOK must NOT be True when APP_ENV='custom_cloud'" in str(exc_custom.value)


def test_config_staging_and_unrecognized_environments_require_strong_keys_and_disable_debug() -> None:
    """Verifies that any environment outside {development, dev, test, local} enforces production invariants."""
    # 1. 'staging' with weak default secret key is rejected
    with pytest.raises(ValidationError) as exc_staging_secret:
        Settings(
            APP_ENV="staging",
            SECRET_KEY="edusense-dev-secret-key-change-in-production-min32chars",
            SEPAY_API_KEY="valid-sepay-api-key",
            SEPAY_ACCOUNT_NUMBER="9876543210",
        )
    assert "SECRET_KEY must be a strong custom secret" in str(exc_staging_secret.value)

    # 2. 'staging' with missing SEPAY_API_KEY is rejected
    with pytest.raises(ValidationError) as exc_staging_sepay:
        Settings(
            APP_ENV="staging",
            SECRET_KEY="a-very-strong-staging-secret-key-32-chars-long",
            SEPAY_API_KEY="",
            SEPAY_ACCOUNT_NUMBER="9876543210",
        )
    assert "SEPAY_API_KEY must be configured when APP_ENV='staging'" in str(exc_staging_sepay.value)

    # 3. Typo/unrecognized environment (e.g. 'prodution', 'uat') enforces strict rules
    with pytest.raises(ValidationError) as exc_typo:
        Settings(
            APP_ENV="prodution",
            SECRET_KEY="a-very-strong-staging-secret-key-32-chars-long",
            SEPAY_API_KEY="",
            SEPAY_ACCOUNT_NUMBER="9876543210",
        )
    assert "SEPAY_API_KEY must be configured when APP_ENV='prodution'" in str(exc_typo.value)

    # 4. Valid staging configuration requires DEBUG=False and strong non-default secrets
    valid_staging = Settings(
        _env_file=None,
        APP_ENV="staging",
        SECRET_KEY="a-very-strong-staging-secret-key-32-chars-long",
        INTERNAL_AI_SERVICE_TOKEN="a-very-strong-internal-service-token-32-chars-long",
        DATABASE_URL="postgresql+asyncpg://stg_user:Str0ngStgDbPass_2026!@postgres:5432/edusense_db",
        MINIO_ACCESS_KEY="stg-minio-access-key",
        MINIO_SECRET_KEY="stg-minio-secret-key-strong",
        SEPAY_API_KEY="valid-sepay-key",
        SEPAY_ACCOUNT_NUMBER="9876543210",
        DEBUG=False,
    )
    assert valid_staging.debug is False
    assert valid_staging.app_env == "staging"


def test_config_dev_environments_permit_insecure_flags() -> None:
    """Verifies that development, dev, test, and local permit dev defaults and insecure flags."""
    for env in ["development", "dev", "test", "local"]:
        s = Settings(
            _env_file=None,
            APP_ENV=env,
            SECRET_KEY="short",
            SEPAY_API_KEY=None,
            ALLOW_INSECURE_WEBHOOK=True,
            DEBUG=True,
        )
        assert s.app_env == env
        assert s.allow_insecure_webhook is True
        assert s.debug is True
        assert s.payments_enabled is False


@pytest.mark.asyncio
async def test_lifespan_startup_enforces_production_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verifies that FastAPI lifespan raises RuntimeError if insecure production settings are bypassed."""
    from fastapi import FastAPI

    app = FastAPI()

    # Create dummy settings simulating an invalid state in production
    dummy = Settings(
        APP_ENV="development",
        SECRET_KEY="a-very-strong-production-secret-key-32-chars-long",
        SEPAY_API_KEY="",
        SEPAY_ACCOUNT_NUMBER="9876543210",
    )
    object.__setattr__(dummy, "app_env", "production")

    monkeypatch.setattr("app.core.lifespan.settings", dummy)

    # 1. Lifespan should raise RuntimeError on missing SEPAY_API_KEY in production
    with pytest.raises(RuntimeError) as exc_info:
        async with lifespan(app):
            pass
    assert "CRITICAL STARTUP ERROR: SEPAY_API_KEY must be configured" in str(exc_info.value)

    # 2. Test dummy account number check in lifespan
    object.__setattr__(dummy, "sepay_api_key", "valid-key-32-chars-long-here")
    object.__setattr__(dummy, "sepay_account_number", "0123456789")
    with pytest.raises(RuntimeError) as exc_info_dummy_acc:
        async with lifespan(app):
            pass
    assert "CRITICAL STARTUP ERROR: SEPAY_ACCOUNT_NUMBER must be configured" in str(exc_info_dummy_acc.value)

    # 3. Test weak secret key check in lifespan
    object.__setattr__(dummy, "sepay_account_number", "9876543210")
    object.__setattr__(dummy, "secret_key", "short")
    with pytest.raises(RuntimeError) as exc_info_weak:
        async with lifespan(app):
            pass
    assert "CRITICAL STARTUP ERROR: Insecure or default SECRET_KEY" in str(exc_info_weak.value)

    # 4. Test allow_insecure_webhook check in lifespan
    object.__setattr__(dummy, "secret_key", "a-very-strong-production-secret-key-32-chars-long")
    object.__setattr__(dummy, "allow_insecure_webhook", True)
    with pytest.raises(RuntimeError) as exc_info2:
        async with lifespan(app):
            pass
    assert "CRITICAL STARTUP ERROR: ALLOW_INSECURE_WEBHOOK must NOT be True" in str(exc_info2.value)


def test_config_forwarded_allow_ips_wildcard_rejected_in_production() -> None:
    """Verifies that FORWARDED_ALLOW_IPS='*' raises ValidationError in production."""
    with pytest.raises(ValidationError) as exc_ips:
        Settings(
            APP_ENV="production",
            SECRET_KEY="a-very-strong-production-secret-key-32-chars-long",
            SEPAY_API_KEY="valid-sepay-key-12345",
            SEPAY_ACCOUNT_NUMBER="9876543210",
            FORWARDED_ALLOW_IPS="*",
        )
    assert "FORWARDED_ALLOW_IPS must NOT be '*'" in str(exc_ips.value)

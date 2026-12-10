"""Regression tests for P2.7 [H4]: Hardened enforce_production_security() fail-fast checks."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def _valid_prod_kwargs(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "_env_file": None,
        "APP_ENV": "production",
        "DEBUG": False,
        "SECRET_KEY": "prod-super-strong-secret-key-at-least-32-characters",
        "INTERNAL_AI_SERVICE_TOKEN": "prod-super-strong-internal-ai-token-32-characters",
        "DATABASE_URL": "postgresql+asyncpg://prod_user:StrongDbPass_2026!@postgres:5432/edusense_db",
        "MINIO_ACCESS_KEY": "prod-minio-user-key",
        "MINIO_SECRET_KEY": "prod-minio-strong-secret-key",
        "SEPAY_API_KEY": "prod-real-sepay-api-key-999",
        "SEPAY_ACCOUNT_NUMBER": "987654321098",
        "ALLOW_INSECURE_WEBHOOK": False,
        "CORS_ORIGINS": ["https://edusense.example.com"],
    }
    base.update(overrides)
    return base


def test_p2_7_valid_production_settings_succeed() -> None:
    cfg = Settings(**_valid_prod_kwargs())  # type: ignore[arg-type]
    assert cfg.app_env == "production"
    assert cfg.debug is False


@pytest.mark.parametrize(
    ("override", "expected_var_name"),
    [
        ({"MINIO_ACCESS_KEY": "minioadmin"}, "MINIO_ACCESS_KEY"),
        ({"MINIO_SECRET_KEY": "minioadmin"}, "MINIO_SECRET_KEY"),
        ({"INTERNAL_AI_SERVICE_TOKEN": "short-token"}, "INTERNAL_AI_SERVICE_TOKEN"),
        (
            {"INTERNAL_AI_SERVICE_TOKEN": "edusense-internal-dev-token-change-in-prod"},
            "INTERNAL_AI_SERVICE_TOKEN",
        ),
        (
            {"DATABASE_URL": "postgresql+asyncpg://edusense_user:edusense_dev_password@postgres:5432/edusense_db"},
            "DATABASE_URL",
        ),
        ({"CORS_ORIGINS": "*"}, "CORS_ORIGINS"),
        ({"DEBUG": True}, "DEBUG"),
        ({"SEPAY_API_KEY": "your-sepay-api-key-here", "SEPAY_WEBHOOK_SECRET": ""}, "SEPAY_API_KEY"),
    ],
)
def test_p2_7_production_rejects_dev_defaults_naming_only_var(
    override: dict[str, object],
    expected_var_name: str,
) -> None:
    with pytest.raises(ValidationError) as exc_info:
        Settings(**_valid_prod_kwargs(**override))  # type: ignore[arg-type]
    msg = str(exc_info.value)
    assert expected_var_name in msg
    # Must never echo raw secret values in our ValueError message (only var name)
    assert "minioadmin" not in msg.split("\n")[1]

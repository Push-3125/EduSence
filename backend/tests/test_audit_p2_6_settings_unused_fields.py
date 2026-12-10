"""Regression tests for P2.6 [R2.2]: Removed 10 unused Settings fields and kept extra='ignore'."""

from __future__ import annotations

import pytest

from app.core.config import Settings

REMOVED_FIELDS = {
    "api_v1_prefix",
    "postgres_host",
    "postgres_port",
    "postgres_db",
    "postgres_user",
    "postgres_password",
    "redis_host",
    "redis_port",
    "redis_db",
    "gemini_embedding_dimension",
}


def test_p2_6_unused_settings_fields_removed() -> None:
    """None of the 10 dead Settings fields should remain declared."""
    present = REMOVED_FIELDS.intersection(Settings.model_fields.keys())
    assert not present, f"Unused Settings fields still present: {present}"


def test_p2_6_settings_starts_cleanly_with_legacy_env_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    """Old .env files containing removed keys must not break startup (extra='ignore')."""
    monkeypatch.setenv("API_V1_PREFIX", "/api/v1")
    monkeypatch.setenv("POSTGRES_HOST", "localhost")
    monkeypatch.setenv("POSTGRES_PORT", "5432")
    monkeypatch.setenv("POSTGRES_DB", "edusense_db")
    monkeypatch.setenv("POSTGRES_USER", "edusense_user")
    monkeypatch.setenv("POSTGRES_PASSWORD", "edusense_dev_password")
    monkeypatch.setenv("REDIS_HOST", "localhost")
    monkeypatch.setenv("REDIS_PORT", "6379")
    monkeypatch.setenv("REDIS_DB", "0")
    monkeypatch.setenv("GEMINI_EMBEDDING_DIMENSION", "384")

    cfg = Settings(_env_file=None)
    assert cfg.embedding_dimension == 384
    assert cfg.model_config.get("extra") == "ignore"

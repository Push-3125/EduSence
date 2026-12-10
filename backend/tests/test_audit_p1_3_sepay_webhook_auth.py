"""Regression tests for P1.3 [N2][M3]: SePay webhook HMAC enforcement without API-key downgrade."""

from __future__ import annotations

import hashlib
import hmac
import time
from types import SimpleNamespace

import pytest

from app.clients.payment_client import PaymentClientAuthError, SePayPaymentClient


def _make_settings(
    *,
    sepay_api_key: str = "",
    sepay_webhook_secret: str = "",
    allow_insecure_webhook: bool = False,
    app_env: str = "production",
    sepay_hmac_tolerance_seconds: int = 300,
) -> SimpleNamespace:
    return SimpleNamespace(
        sepay_api_key=sepay_api_key,
        sepay_webhook_secret=sepay_webhook_secret,
        allow_insecure_webhook=allow_insecure_webhook,
        app_env=app_env,
        sepay_hmac_tolerance_seconds=sepay_hmac_tolerance_seconds,
    )


def test_p1_3_hmac_secret_configured_forbids_api_key_downgrade() -> None:
    """When SEPAY_WEBHOOK_SECRET is configured, omitting X-SePay-Signature must raise even with valid API key."""
    client = SePayPaymentClient(
        app_settings=_make_settings(
            sepay_api_key="static-api-key-123",
            sepay_webhook_secret="hmac-secret-xyz",
        )
    )
    with pytest.raises(PaymentClientAuthError, match="Missing X-SePay-Signature"):
        client.verify_webhook_auth(
            "Apikey static-api-key-123",
            raw_body=b'{"id": 1}',
            signature_header=None,
            timestamp_header=None,
        )


def test_p1_3_empty_keys_and_empty_headers_rejected() -> None:
    """Empty configured keys with ALLOW_INSECURE_WEBHOOK=false must always reject."""
    client = SePayPaymentClient(
        app_settings=_make_settings(
            sepay_api_key="",
            sepay_webhook_secret="",
            allow_insecure_webhook=False,
            app_env="development",
        )
    )
    with pytest.raises(PaymentClientAuthError):
        client.verify_webhook_auth("", raw_body=b"{}", signature_header="", timestamp_header="")


def test_p1_3_valid_hmac_passes_and_expired_timestamp_rejected() -> None:
    """Valid HMAC passes; stale timestamp beyond tolerance is rejected."""
    secret = "hmac-secret-xyz"
    raw_body = b'{"id": 42, "transferAmount": 49000}'
    client = SePayPaymentClient(
        app_settings=_make_settings(
            sepay_api_key="static-api-key-123",
            sepay_webhook_secret=secret,
            sepay_hmac_tolerance_seconds=300,
        )
    )

    now_ts = str(int(time.time()))
    valid_sig = "sha256=" + hmac.new(
        secret.encode("utf-8"),
        f"{now_ts}.".encode("ascii") + raw_body,
        hashlib.sha256,
    ).hexdigest()
    client.verify_webhook_auth(
        None,
        raw_body=raw_body,
        signature_header=valid_sig,
        timestamp_header=now_ts,
    )

    stale_ts = str(int(time.time()) - 600)
    stale_sig = "sha256=" + hmac.new(
        secret.encode("utf-8"),
        f"{stale_ts}.".encode("ascii") + raw_body,
        hashlib.sha256,
    ).hexdigest()
    with pytest.raises(PaymentClientAuthError, match="expired"):
        client.verify_webhook_auth(
            None,
            raw_body=raw_body,
            signature_header=stale_sig,
            timestamp_header=stale_ts,
        )

"""SePay Payment Client encapsulating VietQR URL construction and webhook API Key auth.

Preserves EduSense's production SePay integration:
- Dynamic VietQR image URL generation (`https://qr.sepay.vn/img?...`) using configured bank account.
- Fail-closed inbound webhook authentication (`Authorization: Apikey <key>` / `Bearer <key>`)
  with constant-time comparison (`secrets.compare_digest`) to prevent timing attacks.
"""

from __future__ import annotations

import logging
import secrets
import urllib.parse

from app.core.config import Settings, settings

logger = logging.getLogger("edusense.clients.payment")


class PaymentClientAuthError(Exception):
    """Raised when inbound SePay webhook authentication fails."""


class SePayPaymentClient:
    """Adapter encapsulating SePay VietQR generation and webhook credential verification."""

    VIETQR_BASE_URL = "https://qr.sepay.vn/img"

    def __init__(self, app_settings: Settings | None = None) -> None:
        self.settings = app_settings or settings

    def build_vietqr_url(self, amount_vnd: int, reference_code: str) -> str:
        """Build dynamic SePay VietQR image URL for a pending subscription payment order."""
        account = self.settings.sepay_account_number
        bank = self.settings.sepay_bank_name
        quoted_bank = urllib.parse.quote(bank)
        quoted_des = urllib.parse.quote(reference_code)
        return (
            f"{self.VIETQR_BASE_URL}?acc={account}&bank={quoted_bank}"
            f"&amount={amount_vnd}&des={quoted_des}"
        )

    def verify_webhook_auth(self, auth_header: str | None) -> None:
        """Verify inbound SePay webhook Authorization header fail-closed with constant-time match."""
        configured_key = self.settings.sepay_api_key
        normalized_env = self.settings.app_env.strip().lower()
        is_dev_env = normalized_env in {"development", "dev", "test", "local"}
        if not configured_key or not configured_key.strip():
            if is_dev_env and self.settings.allow_insecure_webhook:
                logger.warning(
                    "SePay webhook auth bypassed because ALLOW_INSECURE_WEBHOOK=True in %s.",
                    normalized_env,
                )
                return
            logger.error("SePay webhook rejected: SEPAY_API_KEY is not configured (fail-closed).")
            raise PaymentClientAuthError("Webhook authentication failed: server misconfiguration.")

        if not auth_header or not auth_header.strip():
            logger.warning("SePay webhook rejected: Missing Authorization header.")
            raise PaymentClientAuthError("Missing Authorization header.")

        expected_bytes = configured_key.strip().encode("ascii", errors="replace")
        try:
            header_bytes = auth_header.strip().encode("ascii")
        except UnicodeEncodeError as exc:
            logger.warning("SePay webhook rejected: Non-ASCII characters in Authorization header.")
            raise PaymentClientAuthError("Invalid API key credentials.") from exc

        matched = False
        if secrets.compare_digest(header_bytes, expected_bytes):
            matched = True
        elif header_bytes.startswith(b"Apikey "):
            token_bytes = header_bytes[len(b"Apikey ") :].strip()
            if secrets.compare_digest(token_bytes, expected_bytes):
                matched = True
        elif header_bytes.startswith(b"Bearer "):
            token_bytes = header_bytes[len(b"Bearer ") :].strip()
            if secrets.compare_digest(token_bytes, expected_bytes):
                matched = True

        if not matched:
            logger.warning("SePay webhook rejected: Invalid API key credentials.")
            raise PaymentClientAuthError("Invalid API key credentials.")


_default_payment_client: SePayPaymentClient | None = None


def get_payment_client() -> SePayPaymentClient:
    """FastAPI dependency returning SePayPaymentClient singleton."""
    global _default_payment_client
    if _default_payment_client is None:
        _default_payment_client = SePayPaymentClient()
    return _default_payment_client


__all__ = [
    "PaymentClientAuthError",
    "SePayPaymentClient",
    "get_payment_client",
]

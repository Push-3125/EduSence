"""SePay Payment Client encapsulating VietQR URL construction, webhook auth, and API v2 client.

Preserves EduSense's production SePay integration:
- Dynamic VietQR image URL generation (`https://vietqr.app/img?...`) using configured bank account.
- Fail-closed inbound webhook authentication supporting both HMAC-SHA256 (`X-SePay-Signature` +
  `X-SePay-Timestamp` over raw request bytes) and API Key (`Authorization: Apikey <key>` /
  `Bearer <key>`) with constant-time comparison (`secrets.compare_digest`).
- SePay API v2 transaction lookup client for scheduled reconciliation.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import secrets
import time
import urllib.parse
from typing import Any

import httpx

from app.core.config import Settings, settings

logger = logging.getLogger("edusense.clients.payment")


class PaymentClientAuthError(Exception):
    """Raised when inbound SePay webhook authentication fails."""


class PaymentClientAPIError(Exception):
    """Raised when outbound SePay API v2 requests fail."""


class SePayPaymentClient:
    """Adapter encapsulating SePay VietQR generation, webhook auth, and API v2 queries."""

    VIETQR_BASE_URL = "https://vietqr.app/img"

    def __init__(self, app_settings: Settings | None = None) -> None:
        self.settings = app_settings or settings

    def build_vietqr_url(self, amount_vnd: int, reference_code: str) -> str:
        """Build dynamic VietQR image URL for a pending subscription payment order."""
        base_url = (
            getattr(self.settings, "sepay_qr_base_url", None) or self.VIETQR_BASE_URL
        ).rstrip("/")
        account = self.settings.sepay_account_number
        bank = self.settings.sepay_bank_name
        quoted_bank = urllib.parse.quote(bank)
        quoted_des = urllib.parse.quote(reference_code)
        url = (
            f"{base_url}?acc={account}&bank={quoted_bank}"
            f"&amount={amount_vnd}&des={quoted_des}"
        )
        template = getattr(self.settings, "sepay_qr_template", "")
        if template and str(template).strip():
            url += f"&template={urllib.parse.quote(str(template).strip())}"
        return url

    def _verify_hmac_signature(
        self,
        *,
        raw_body: bytes | None,
        signature_header: str,
        timestamp_header: str | None,
    ) -> None:
        """Verify X-SePay-Signature (sha256=<hex>) over `{X-SePay-Timestamp}.{raw_body}`."""
        webhook_secret = getattr(self.settings, "sepay_webhook_secret", None)
        if not webhook_secret or not webhook_secret.strip():
            logger.error(
                "SePay HMAC webhook rejected: SEPAY_WEBHOOK_SECRET is not configured (fail-closed)."
            )
            raise PaymentClientAuthError("Webhook authentication failed: server misconfiguration.")

        if not timestamp_header or not timestamp_header.strip():
            logger.warning("SePay HMAC webhook rejected: Missing X-SePay-Timestamp header.")
            raise PaymentClientAuthError("Missing X-SePay-Timestamp header.")

        ts_str = timestamp_header.strip()
        try:
            ts_val = int(ts_str)
        except ValueError as exc:
            logger.warning("SePay HMAC webhook rejected: Invalid X-SePay-Timestamp header.")
            raise PaymentClientAuthError("Invalid X-SePay-Timestamp header.") from exc

        tolerance = int(getattr(self.settings, "sepay_hmac_tolerance_seconds", 300) or 300)
        if abs(time.time() - ts_val) > tolerance:
            logger.warning("SePay HMAC webhook rejected: Stale webhook timestamp.")
            raise PaymentClientAuthError("Webhook timestamp expired.")

        if raw_body is None:
            logger.error("SePay HMAC webhook rejected: Missing raw request body for HMAC verification.")
            raise PaymentClientAuthError("Missing raw request body for HMAC verification.")

        sig_clean = signature_header.strip()
        provided_hex = sig_clean[7:].strip() if sig_clean.lower().startswith("sha256=") else sig_clean
        signed_payload = f"{ts_str}.".encode("ascii") + raw_body
        expected_hex = hmac.new(
            webhook_secret.strip().encode("utf-8"),
            signed_payload,
            hashlib.sha256,
        ).hexdigest()

        if not provided_hex or not secrets.compare_digest(provided_hex.lower(), expected_hex.lower()):
            logger.warning("SePay HMAC webhook rejected: Invalid signature.")
            raise PaymentClientAuthError("Invalid webhook signature.")

    def verify_webhook_auth(
        self,
        auth_header: str | None,
        *,
        raw_body: bytes | None = None,
        signature_header: str | None = None,
        timestamp_header: str | None = None,
    ) -> None:
        """Verify inbound SePay webhook via HMAC-SHA256 or API Key fail-closed.

        When SEPAY_WEBHOOK_SECRET is configured, valid HMAC signature + timestamp is
        strictly required — never downgrade to static API key authentication.
        """
        webhook_secret = getattr(self.settings, "sepay_webhook_secret", None)
        has_webhook_secret = bool(webhook_secret and webhook_secret.strip())

        if has_webhook_secret:
            if not signature_header or not signature_header.strip():
                logger.warning("SePay HMAC webhook rejected: Missing X-SePay-Signature header.")
                raise PaymentClientAuthError("Missing X-SePay-Signature header.")
            self._verify_hmac_signature(
                raw_body=raw_body,
                signature_header=signature_header,
                timestamp_header=timestamp_header,
            )
            return

        if signature_header and signature_header.strip():
            self._verify_hmac_signature(
                raw_body=raw_body,
                signature_header=signature_header,
                timestamp_header=timestamp_header,
            )
            return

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

    async def fetch_transactions(
        self,
        *,
        transaction_date_from: str | None = None,
        since_id: str | None = None,
        query: str | None = None,
        per_page: int = 100,
        max_pages: int = 5,
    ) -> list[dict[str, Any]]:
        """Pull transactions from SePay API v2 for reconciliation; returns [] if token unset."""
        token = getattr(self.settings, "sepay_api_token", None)
        if not token or not str(token).strip():
            return []

        base_url = (
            getattr(self.settings, "sepay_api_base_url", None) or "https://userapi.sepay.vn/v2"
        ).rstrip("/")
        url = f"{base_url}/transactions"
        headers = {
            "Authorization": f"Bearer {str(token).strip()}",
            "Accept": "application/json",
        }

        all_rows: list[dict[str, Any]] = []
        seen_ids: set[str] = set()

        async with httpx.AsyncClient(timeout=15.0) as client:
            for page in range(1, max_pages + 1):
                params: dict[str, str | int] = {"per_page": per_page, "page": page}
                if transaction_date_from:
                    params["transaction_date_from"] = transaction_date_from
                if since_id:
                    params["since_id"] = since_id
                if query:
                    params["q"] = query

                resp: httpx.Response | None = None
                for attempt in range(3):
                    resp = await client.get(url, headers=headers, params=params)
                    if resp.status_code != 429 or attempt == 2:
                        break
                    retry_after_raw = resp.headers.get("Retry-After", "1")
                    try:
                        delay = min(float(retry_after_raw), 5.0)
                    except ValueError:
                        delay = 1.0
                    await asyncio.sleep(max(delay, 0.2))

                assert resp is not None
                if resp.status_code >= 400:
                    raise PaymentClientAPIError(f"SePay API v2 request failed with HTTP {resp.status_code}.")

                payload = resp.json()
                raw_rows = (
                    payload.get("transactions")
                    if isinstance(payload, dict) and "transactions" in payload
                    else (payload.get("data") if isinstance(payload, dict) else [])
                )
                if not isinstance(raw_rows, list) or not raw_rows:
                    break

                added_this_page = 0
                for row in raw_rows:
                    if not isinstance(row, dict):
                        continue
                    row_id = str(row.get("id") or "")
                    if row_id and row_id in seen_ids:
                        continue
                    if row_id:
                        seen_ids.add(row_id)
                    all_rows.append(row)
                    added_this_page += 1

                if len(raw_rows) < per_page or added_this_page == 0:
                    break
                if page < max_pages:
                    await asyncio.sleep(0.2)

        return all_rows


_default_payment_client: SePayPaymentClient | None = None


def get_payment_client() -> SePayPaymentClient:
    """FastAPI dependency returning SePayPaymentClient singleton."""
    global _default_payment_client
    if _default_payment_client is None:
        _default_payment_client = SePayPaymentClient()
    return _default_payment_client


__all__ = [
    "PaymentClientAPIError",
    "PaymentClientAuthError",
    "SePayPaymentClient",
    "get_payment_client",
]

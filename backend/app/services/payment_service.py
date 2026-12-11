"""SePay payment gateway service implementing VietQR, webhook processing, and subscription management."""

import inspect
import json
import logging
import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import Depends

from app.clients.payment_client import PaymentClientAuthError, SePayPaymentClient
from app.core.config import Settings, get_settings
from app.repositories.payment_repo import (
    PaymentRepository,
    PaymentTransaction,
    get_payment_repo,
)
from app.services.email_service import get_email_service

logger = logging.getLogger("edusense.payments")

PAYMENT_ORDER_VALIDITY_HOURS = 24
PAYMENT_ORDER_VALIDITY = timedelta(hours=PAYMENT_ORDER_VALIDITY_HOURS)

SAFE_HEADER_WHITELIST = frozenset(
    {
        "content-type",
        "user-agent",
        "x-request-id",
        "cf-ray",
        "x-forwarded-for",
        "x-sepay-request-id",
    }
)


def extract_safe_headers(headers: dict[str, str] | None) -> dict[str, str]:
    """Filter request headers to keep only safe, audit-relevant headers."""
    if not headers:
        return {}
    filtered = {}
    for key, value in headers.items():
        lowered = key.lower().strip()
        if lowered in SAFE_HEADER_WHITELIST:
            filtered[lowered] = str(value)[:255]
    return filtered


def parse_transaction_date(
    raw_date: Any, received_at: datetime | None = None
) -> datetime:
    """Parse transactionDate and clamp to received_at +/- 1 day (Rule 2.7b). Always returns valid UTC datetime."""
    now = received_at or datetime.now(UTC)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)

    parsed: datetime | None = None
    if raw_date and isinstance(raw_date, str):
        for fmt in (
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M:%S%z",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%dT%H:%M:%SZ",
            "%Y-%m-%dT%H:%M:%S%z",
        ):
            try:
                dt = datetime.strptime(raw_date.strip(), fmt)
                if dt.tzinfo is None:
                    # Note: SePay transactionDate format/timezone is unverified against official docs
                    vn_tz = ZoneInfo("Asia/Ho_Chi_Minh")
                    dt = dt.replace(tzinfo=vn_tz)
                parsed = dt.astimezone(UTC)
                break
            except (ValueError, TypeError):
                continue
    elif isinstance(raw_date, datetime):
        if raw_date.tzinfo is None:
            raw_date = raw_date.replace(tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))
        parsed = raw_date.astimezone(UTC)

    if parsed is None:
        return now

    # Clamp to received_at +/- 1 day
    one_day = timedelta(days=1)
    if parsed < (now - one_day) or parsed > (now + one_day):
        return now

    return parsed


def extract_reference_code(payload: dict[str, Any] | str) -> str | None:
    """Extract reference code strictly matching EDU + 8 hex uppercase format (Rule 2.5)."""
    if isinstance(payload, str):
        candidates = [payload]
    else:
        candidates = [
            str(payload.get("code") or ""),
            str(payload.get("content") or ""),
            str(payload.get("description") or ""),
        ]
    combined = " ".join(candidates)
    match = re.search(r"EDU[0-9A-Fa-f]{8}", combined, re.IGNORECASE)
    if match:
        return match.group(0).upper()
    return None


class PaymentServiceError(Exception):
    """Base exception for payment service domain errors."""


class PaymentNotFoundError(PaymentServiceError):
    """Raised when payment order is not found."""


class PaymentAuthenticationError(PaymentServiceError):
    """Raised when webhook authentication fails."""
    status_code: int = 401


class PaymentValidationError(PaymentServiceError):
    """Raised when payment request input or webhook payload is invalid."""


class PaymentFeatureDisabledError(PaymentServiceError):
    """Raised when payment creation is disabled via feature flag or incomplete configuration."""


@dataclass
class PaymentOrderDTO:
    """Data transfer object representing a created payment QR order."""

    payment_id: uuid.UUID
    reference_code: str
    amount_vnd: int
    qr_url: str
    account_number: str
    bank_name: str
    status: str


@dataclass
class PaymentStatusDTO:
    """Data transfer object for polling payment order status."""

    payment_id: uuid.UUID
    reference_code: str
    amount_vnd: int
    status: str
    paid_at: datetime | None
    plan_code: str


@dataclass
class WebhookProcessResult:
    """Unified outcome for webhook processing across all status branches."""

    success: bool
    processed: bool
    status: str
    outcome: str | None = None
    message: str | None = None
    deduplicated: bool = False

    def __bool__(self) -> bool:
        return self.processed

    def __eq__(self, other: object) -> bool:
        if isinstance(other, bool):
            return self.processed == other
        if isinstance(other, WebhookProcessResult):
            return (
                self.success == other.success
                and self.processed == other.processed
                and self.status == other.status
                and self.outcome == other.outcome
            )
        return False

    def get(self, key: str, default: Any = None) -> Any:
        return getattr(self, key, default)

    def __getitem__(self, key: str) -> Any:
        return getattr(self, key)

    def to_dict(self) -> dict[str, Any]:
        return {
            "success": self.success,
            "data": {
                "processed": self.processed,
                "status": self.status,
                "outcome": self.outcome,
            },
            "message": self.message or f"Webhook processed with status: {self.status}",
        }


class PaymentService:
    """Core domain service for SePay payments, VietQR generation, and ledger management."""

    def __init__(
        self,
        payment_repo: PaymentRepository,
        settings_obj: Settings | None = None,
        payment_client: SePayPaymentClient | None = None,
    ) -> None:
        self.payment_repo = payment_repo
        self.settings = settings_obj or get_settings()
        self.payment_client = payment_client or SePayPaymentClient(self.settings)

    def verify_webhook_auth(
        self,
        auth_header: str | None,
        *,
        raw_body: bytes | None = None,
        signature_header: str | None = None,
        timestamp_header: str | None = None,
    ) -> None:
        """Validate SePay webhook HMAC-SHA256 or API key fail-closed via SePayPaymentClient."""
        try:
            self.payment_client.verify_webhook_auth(
                auth_header,
                raw_body=raw_body,
                signature_header=signature_header,
                timestamp_header=timestamp_header,
            )
        except PaymentClientAuthError as exc:
            raise PaymentAuthenticationError(str(exc)) from exc

    def _send_admin_alert_email(
        self,
        sepay_transaction_id: str,
        reference_code: str | None,
        transfer_amount: int,
        review_reason: str,
    ) -> None:
        """Send admin alert email for anomalous webhook events without sensitive customer/bank info (Section 3.2)."""
        admin_email = getattr(self.settings, "admin_alert_email", "")
        if not admin_email or not admin_email.strip():
            return
        try:
            is_test = (self.settings.app_env == "test")
            email_svc = get_email_service(test_mode=is_test)
            subject = f"[EduSense Alert] Cần tra soát giao dịch thanh toán {sepay_transaction_id}"
            ref_text = reference_code or "Không xác định"
            body = (
                f"Kính gửi Quản trị viên EduSense,\n\n"
                f"Hệ thống phát hiện giao dịch cần tra soát:\n"
                f"- Mã giao dịch SePay: {sepay_transaction_id}\n"
                f"- Mã đơn hàng: {ref_text}\n"
                f"- Số tiền giao dịch: {transfer_amount:,.0f} VND\n"
                f"- Lý do tra soát: {review_reason}\n\n"
                f"Vui lòng đăng nhập trang quản trị để xử lý đối soát.\n\n"
                f"Trân trọng,\nEduSense Automated Security Guard"
            )
            email_svc.send_email_background(
                to_email=admin_email.strip(),
                subject=subject,
                body_text=body,
            )
        except Exception as exc:
            logger.error("Failed to dispatch admin alert email for %s: %s", sepay_transaction_id, exc)

    async def _safe_notify_admins(
        self,
        sepay_transaction_id: str,
        reference_code: str | None,
        transfer_amount: int,
        review_reason: str,
    ) -> None:
        """Dispatches in-app notification and email alert without crashing main workflow (Rule 2.6)."""
        try:
            await self.payment_repo.notify_admins_for_review(
                sepay_transaction_id=sepay_transaction_id,
                reference_code=reference_code,
                transfer_amount=transfer_amount,
                review_reason=review_reason,
            )
        except Exception as notif_err:
            logger.error("Admin review notification failed: %s", notif_err)

        self._send_admin_alert_email(
            sepay_transaction_id=sepay_transaction_id,
            reference_code=reference_code,
            transfer_amount=transfer_amount,
            review_reason=review_reason,
        )

    async def create_payment_qr(
        self, user_id: uuid.UUID, plan_code: str = "pro"
    ) -> PaymentOrderDTO:
        """Create a pending subscription and PaymentTransaction with VietQR format."""
        if not self.settings.payments_enabled:
            raise PaymentFeatureDisabledError(
                "Tính năng thanh toán nâng cấp tài khoản tạm thời ngừng phục vụ để bảo trì. Vui lòng quay lại sau."
            )
        has_webhook_auth = bool(
            (self.settings.sepay_api_key and self.settings.sepay_api_key.strip())
            or (
                getattr(self.settings, "sepay_webhook_secret", None)
                and str(self.settings.sepay_webhook_secret).strip()
            )
        )
        if (
            not self.settings.sepay_account_number
            or self.settings.sepay_account_number.strip() in ("", "0123456789")
            or not has_webhook_auth
        ):
            raise PaymentFeatureDisabledError(
                "Cổng thanh toán chưa được cấu hình đầy đủ. Vui lòng liên hệ quản trị viên."
            )
        plan = await self.payment_repo.get_plan_by_code(plan_code)
        if not plan:
            raise PaymentValidationError(f"Invalid subscription plan code: '{plan_code}'.")
        if plan.price_vnd is None:
            raise PaymentValidationError(f"Subscription plan '{plan_code}' has no configured price.")

        amount_vnd: int = int(plan.price_vnd)
        plan_id = plan.id

        # Unique 8-hex uppercase reference code (Rule 2.5)
        candidate_reference_code = f"EDU{secrets.token_hex(4).upper()}"

        account = self.settings.sepay_account_number
        bank = self.settings.sepay_bank_name

        transaction, _ = await self.payment_repo.get_or_create_pending_payment_order(
            user_id=user_id,
            plan_id=plan_id,
            amount_vnd=amount_vnd,
            reference_code=candidate_reference_code,
            validity_window=PAYMENT_ORDER_VALIDITY,
        )

        reference_code = transaction.reference_code or candidate_reference_code
        qr_url = self.payment_client.build_vietqr_url(
            amount_vnd=amount_vnd,
            reference_code=reference_code,
        )

        return PaymentOrderDTO(
            payment_id=transaction.id,
            reference_code=reference_code,
            amount_vnd=amount_vnd,
            qr_url=qr_url,
            account_number=account,
            bank_name=bank,
            status=transaction.status,
        )

    async def get_payment_status(
        self, user_id: uuid.UUID, payment_id: uuid.UUID
    ) -> PaymentStatusDTO:
        """Query payment transaction status with strict tenant isolation."""
        transaction = await self.payment_repo.get_transaction(
            user_id=user_id, transaction_id=payment_id
        )
        if not transaction:
            raise PaymentNotFoundError(
                f"Payment transaction '{payment_id}' not found for user."
            )

        plan_code = "pro"
        if transaction.subscription and transaction.subscription.plan:
            plan_code = transaction.subscription.plan.code
        elif transaction.subscription and transaction.subscription.plan_id:
            plan = await self.payment_repo.get_plan_by_id(transaction.subscription.plan_id)
            if plan:
                plan_code = plan.code

        return PaymentStatusDTO(
            payment_id=transaction.id,
            reference_code=transaction.reference_code or "",
            amount_vnd=transaction.amount_vnd,
            status=transaction.status,
            paid_at=transaction.paid_at,
            plan_code=plan_code,
        )

    async def process_sepay_webhook(
        self,
        payload: dict[str, Any],
        auth_header: str | None = None,
        headers: dict[str, str] | None = None,
        received_at: datetime | None = None,
        *,
        raw_body: bytes | None = None,
        signature_header: str | None = None,
        timestamp_header: str | None = None,
        _skip_auth: bool = False,
    ) -> WebhookProcessResult:
        """Validate and apply SePay webhook payment event atomically using two-phase event ledger."""
        # 1. Authenticate webhook request fail-closed (skipped only for trusted internal reconciliation)
        if not _skip_auth:
            self.verify_webhook_auth(
                auth_header,
                raw_body=raw_body,
                signature_header=signature_header,
                timestamp_header=timestamp_header,
            )

        # Body size limit check (64KB)
        try:
            payload_bytes = json.dumps(payload).encode("utf-8")
            if len(payload_bytes) > 65536:
                raise PaymentValidationError("Payload exceeds maximum size limit (64KB).")
        except TypeError:
            pass

        # 2. Extract transfer details (Rule: missing id or transferType raises 400 before recording)
        raw_id = payload.get("id")
        if raw_id is None:
            raise PaymentValidationError("Missing required 'id' in SePay webhook payload.")
        sepay_transaction_id = str(raw_id).strip()

        raw_direction = payload.get("transferType") or payload.get("transfer_type")
        if not raw_direction:
            logger.warning(
                "SePay webhook rejected: Missing required 'transferType' for sepay_transaction_id=%s.",
                sepay_transaction_id,
            )
            raise PaymentValidationError("Missing required 'transferType' in SePay webhook payload.")

        direction = str(raw_direction).strip().lower()

        # Extract transfer amount
        raw_amount = (
            payload.get("transferAmount")
            or payload.get("amount")
            or payload.get("transfer_amount")
            or 0
        )
        try:
            transfer_amount = int(float(raw_amount))
        except (ValueError, TypeError):
            raise PaymentValidationError(f"Invalid transfer amount in payload: {raw_amount}")

        # Extract transfer reference code using strict EDU + 8 hex regex (Rule 2.5)
        ref_code = extract_reference_code(payload)

        # Clamped transactionDate (Rule 2.7b)
        tx_date = parse_transaction_date(payload.get("transactionDate"), received_at=received_at)
        safe_headers = extract_safe_headers(headers)

        lock_timeout = getattr(self.settings, "webhook_event_lock_timeout_seconds", 300)

        # Phase 1: Record to Event Ledger (INSERT ... ON CONFLICT DO NOTHING) in separate transaction
        # If recording to DB fails (e.g. database down), exception propagates to return HTTP 5xx.
        event = await self.payment_repo.record_webhook_event_if_not_exists(
            provider="sepay",
            sepay_transaction_id=sepay_transaction_id,
            transfer_amount=transfer_amount,
            transfer_type=direction,
            raw_payload=payload,
            filtered_headers=safe_headers,
            reference_code=ref_code,
            transaction_date=tx_date,
        )

        # Check deduplication on event status:
        if event.status in ["processed", "ignored", "needs_review"]:
            logger.info(
                "SePay webhook event deduplicated: sepay_transaction_id=%s already in status='%s'.",
                sepay_transaction_id,
                event.status,
            )
            is_paid_verdict = event.status == "processed"
            return WebhookProcessResult(
                success=is_paid_verdict,
                processed=is_paid_verdict,
                status=event.status,
                outcome=event.outcome,
                message=f"Event already finalized with status: {event.status}",
                deduplicated=True,
            )

        # Check processing lock
        if event.status == "processing":
            now = datetime.now(UTC)
            locked_at = (
                event.locked_at if event.locked_at and event.locked_at.tzinfo
                else (event.locked_at.replace(tzinfo=UTC) if event.locked_at else None)
            )
            if locked_at and (now - locked_at) < timedelta(seconds=lock_timeout):
                logger.info(
                    "SePay webhook event in progress: sepay_transaction_id=%s locked at %s.",
                    sepay_transaction_id,
                    locked_at,
                )
                return WebhookProcessResult(
                    success=False,
                    processed=False,
                    status="in_progress",
                    message="Event is currently being processed by another worker.",
                )

        # Claim event atomically:
        claimed = await self.payment_repo.claim_webhook_event(event.id, stale_threshold_seconds=lock_timeout)
        if not claimed:
            logger.info(
                "SePay webhook event claim race missed: sepay_transaction_id=%s claimed concurrently.",
                sepay_transaction_id,
            )
            return WebhookProcessResult(
                success=False,
                processed=False,
                status="in_progress",
                message="Event claimed concurrently by another worker.",
            )

        # Phase 2: Business processing isolated in a savepoint so Phase 2 errors
        # roll back business writes without wiping Phase 1's event ledger row (R-2).
        claimed_event_id = claimed.id
        if claimed.created_at:
            tx_date = parse_transaction_date(payload.get("transactionDate"), received_at=claimed.created_at)
        session = getattr(self.payment_repo, "session", None)
        use_savepoint = session is not None and callable(getattr(session, "begin_nested", None))
        try:
            if use_savepoint:
                if session is None:
                    raise RuntimeError("Savepoint requested without an active database session.")
                async with session.begin_nested():
                    return await self._execute_webhook_phase2(
                        claimed=claimed,
                        payload=payload,
                        sepay_transaction_id=sepay_transaction_id,
                        direction=direction,
                        transfer_amount=transfer_amount,
                        ref_code=ref_code,
                        tx_date=tx_date,
                    )
            return await self._execute_webhook_phase2(
                claimed=claimed,
                payload=payload,
                sepay_transaction_id=sepay_transaction_id,
                direction=direction,
                transfer_amount=transfer_amount,
                ref_code=ref_code,
                tx_date=tx_date,
            )
        except PaymentValidationError as val_err:
            # Rule 2.1b: PaymentValidationError in Phase 2 -> status='needs_review', outcome='invalid_payload', no retry
            logger.warning("SePay webhook validation error in phase 2 for event %s: %s", claimed_event_id, val_err)
            if not use_savepoint:
                await self.payment_repo.rollback()
            await self.payment_repo.update_webhook_event_status(
                claimed_event_id,
                status="needs_review",
                outcome="invalid_payload",
                error_message=str(val_err),
            )
            await self._safe_notify_admins(
                sepay_transaction_id=sepay_transaction_id,
                reference_code=ref_code,
                transfer_amount=transfer_amount,
                review_reason="invalid_payload",
            )
            return WebhookProcessResult(
                success=False,
                processed=False,
                status="needs_review",
                outcome="invalid_payload",
                message=str(val_err),
            )

        except Exception as exc:
            # Rule 2.1a & 2.1c: rollback Phase 2 only (via savepoint on real DB) before recording failed;
            # if recording failed errors, re-raise 5xx so SePay retries.
            logger.exception("Error processing SePay webhook event %s in transaction 2", claimed_event_id)
            try:
                if not use_savepoint:
                    await self.payment_repo.rollback()
                await self.payment_repo.update_webhook_event_status(
                    claimed_event_id,
                    status="failed",
                    error_message=str(exc),
                    increment_retry=True,
                )
                self._send_admin_alert_email(
                    sepay_transaction_id=sepay_transaction_id,
                    reference_code=ref_code,
                    transfer_amount=transfer_amount,
                    review_reason="processing_failed",
                )
            except Exception:
                logger.exception("Failed to persist failed status in ledger for event %s", claimed_event_id)
                raise
            return WebhookProcessResult(
                success=False,
                processed=False,
                status="failed",
                message="Webhook queued for retry",
            )

    async def _execute_webhook_phase2(
        self,
        *,
        claimed: Any,
        payload: dict[str, Any],
        sepay_transaction_id: str,
        direction: str,
        transfer_amount: int,
        ref_code: str | None,
        tx_date: datetime,
    ) -> WebhookProcessResult:
        """Execute Phase 2 webhook business logic inside a savepoint boundary."""
        # 2.0 Account number mismatch check (Rule 2.11)
        raw_account = payload.get("accountNumber") or payload.get("account_number")
        configured_account = getattr(self.settings, "sepay_account_number", "")
        if raw_account and configured_account:
            payload_acc = str(raw_account).strip()
            cfg_acc = str(configured_account).strip()
            if payload_acc and cfg_acc and payload_acc != cfg_acc:
                logger.warning(
                    "SePay webhook account mismatch: payload=%s != config=%s (sepay_transaction_id=%s).",
                    payload_acc,
                    cfg_acc,
                    sepay_transaction_id,
                )
                await self.payment_repo.update_webhook_event_status(
                    claimed.id,
                    status="needs_review",
                    outcome="account_mismatch",
                    error_message=f"Recipient account number mismatch: {payload_acc} != {cfg_acc}",
                )
                await self._safe_notify_admins(
                    sepay_transaction_id=sepay_transaction_id,
                    reference_code=ref_code,
                    transfer_amount=transfer_amount,
                    review_reason="account_mismatch",
                )
                return WebhookProcessResult(
                    success=False,
                    processed=False,
                    status="needs_review",
                    outcome="account_mismatch",
                    message="Recipient account number does not match configured account.",
                )

        # 2.1 Outbound transfer -> Ignored
        if direction == "out":
            logger.info(
                "SePay webhook ignored: Outgoing transfer ('out') skipped for sepay_transaction_id=%s.",
                sepay_transaction_id,
            )
            await self.payment_repo.update_webhook_event_status(
                claimed.id, status="ignored", outcome="outbound_transfer"
            )
            return WebhookProcessResult(
                success=False,
                processed=False,
                status="ignored",
                outcome="outbound_transfer",
                message="Outgoing transfer ignored.",
            )

        if direction != "in":
            raise PaymentValidationError(
                f"Invalid transfer direction: '{direction}'. Only incoming transfers ('in') are accepted."
            )

        # 2.2 Match order by reference code with FOR UPDATE row lock (Rule 2.2a)
        tx: PaymentTransaction | None = None
        if ref_code:
            tx = await self.payment_repo.get_transaction_by_reference_for_update(ref_code)

        if not tx:
            logger.warning(
                "SePay webhook unmatched: No payment order found for reference='%s' (sepay_transaction_id=%s).",
                ref_code,
                sepay_transaction_id,
            )
            await self.payment_repo.update_webhook_event_status(
                claimed.id,
                status="needs_review",
                outcome="unmatched_reference",
                error_message=f"No matching order found for reference '{ref_code}'",
            )
            await self._safe_notify_admins(
                sepay_transaction_id=sepay_transaction_id,
                reference_code=ref_code,
                transfer_amount=transfer_amount,
                review_reason="unmatched_reference",
            )
            return WebhookProcessResult(
                success=False,
                processed=False,
                status="needs_review",
                outcome="unmatched_reference",
                message="No matching order found for reference code.",
            )

        # Acquire User FOR UPDATE BEFORE writing payment_webhook_events.user_id
        # (FK takes FOR KEY SHARE on users; locking User first eliminates same-user deadlocks).
        lock_user_fn = getattr(self.payment_repo, "lock_user_for_update", None)
        if callable(lock_user_fn):
            lock_res = lock_user_fn(tx.user_id)
            if inspect.isawaitable(lock_res):
                await lock_res

        # Link event with transaction and user (flushed, retains FOR UPDATE row lock)
        await self.payment_repo.update_webhook_event_status(
            claimed.id,
            status="processing",
            transaction_id=tx.id,
            user_id=tx.user_id,
        )

        # 2.3 Completed order receiving new event (Rule 2.3)
        if tx.status == "completed":
            if tx.sepay_transaction_id == sepay_transaction_id:
                logger.info(
                    "SePay webhook transaction already completed by same sepay_id=%s for reference='%s'.",
                    sepay_transaction_id,
                    tx.reference_code,
                )
                await self.payment_repo.update_webhook_event_status(
                    claimed.id,
                    status="processed",
                    outcome="already_completed",
                    transaction_id=tx.id,
                    user_id=tx.user_id,
                )
                return WebhookProcessResult(
                    success=True,
                    processed=True,
                    status="processed",
                    outcome="already_completed",
                    message="Transaction already completed by this payment event.",
                    deduplicated=True,
                )
            else:
                # Separate transfer with same reference to an already completed order (Rule 2.3: duplicate payment)
                logger.warning(
                    "Duplicate payment detected: tx=%s already completed by sepay_id=%s, received new sepay_id=%s.",
                    tx.id,
                    tx.sepay_transaction_id,
                    sepay_transaction_id,
                )
                await self.payment_repo.update_webhook_event_status(
                    claimed.id,
                    status="needs_review",
                    outcome="duplicate_payment",
                    transaction_id=tx.id,
                    user_id=tx.user_id,
                    error_message="Duplicate payment received for already completed transaction",
                )
                # Mark refund_status as pending_refund on transaction (Rule 2.3)
                await self.payment_repo.update_transaction_refund_status(
                    transaction_id=tx.id,
                    refund_status="pending_refund",
                    review_reason="duplicate_payment",
                )
                await self._safe_notify_admins(
                    sepay_transaction_id=sepay_transaction_id,
                    reference_code=tx.reference_code,
                    transfer_amount=transfer_amount,
                    review_reason="duplicate_payment",
                )
                return WebhookProcessResult(
                    success=False,
                    processed=False,
                    status="needs_review",
                    outcome="duplicate_payment",
                    message="Duplicate payment received for already completed transaction.",
                )
        elif tx.status in {"failed", "refunded"}:
            logger.warning(
                "Order reference='%s' has status='%s' (not payable); receiving money -> needs_review, "
                "outcome='order_not_payable'.",
                tx.reference_code,
                tx.status,
            )
            total_received = await self.payment_repo.get_total_received_amount_for_transaction(tx.id)
            if total_received == 0:
                total_received = transfer_amount
            await self.payment_repo.mark_transaction_needs_review(
                transaction_id=tx.id,
                amount_received_vnd=total_received,
                review_reason="order_not_payable",
                provider_payload=payload,
            )
            await self.payment_repo.update_webhook_event_status(
                claimed.id,
                status="needs_review",
                outcome="order_not_payable",
                transaction_id=tx.id,
                user_id=tx.user_id,
                error_message=f"Order in non-payable state '{tx.status}' received payment",
            )
            await self._safe_notify_admins(
                sepay_transaction_id=sepay_transaction_id,
                reference_code=tx.reference_code,
                transfer_amount=transfer_amount,
                review_reason="order_not_payable",
            )
            return WebhookProcessResult(
                success=False,
                processed=False,
                status="needs_review",
                outcome="order_not_payable",
                message=f"Order '{tx.reference_code}' is in '{tx.status}' state and not payable; routed to admin review.",  # noqa: E501
            )

        # 2.4 Calculate total amount received across all incoming events for this transaction (Rule 2.4)
        total_received = await self.payment_repo.get_total_received_amount_for_transaction(tx.id)
        if total_received == 0:
            total_received = transfer_amount

        # 2.5 Partial payment / Underpayment check (Rule 2.4)
        if transfer_amount < tx.amount_vnd:
            if total_received >= tx.amount_vnd:
                # Partial transfers sum is sufficient, but individual transfer was partial (Rule 2.4)
                logger.warning(
                    "SePay webhook partial transfers accumulated %d >= %d VND for reference='%s' -> needs_review.",
                    total_received,
                    tx.amount_vnd,
                    tx.reference_code,
                )
                await self.payment_repo.mark_transaction_needs_review(
                    transaction_id=tx.id,
                    amount_received_vnd=total_received,
                    review_reason="partial_sum_sufficient",
                    provider_payload=payload,
                )
                await self.payment_repo.update_webhook_event_status(
                    claimed.id,
                    status="needs_review",
                    outcome="partial_sum_sufficient",
                    transaction_id=tx.id,
                    user_id=tx.user_id,
                    error_message=f"Accumulated partial sum {total_received} >= {tx.amount_vnd} requires admin review",  # noqa: E501
                )
                await self._safe_notify_admins(
                    sepay_transaction_id=sepay_transaction_id,
                    reference_code=tx.reference_code,
                    transfer_amount=transfer_amount,
                    review_reason="partial_sum_sufficient",
                )
                return WebhookProcessResult(
                    success=False,
                    processed=False,
                    status="needs_review",
                    outcome="partial_sum_sufficient",
                    message=f"Partial payments accumulated to {total_received} VND; routed to admin review.",
                )
            else:
                logger.warning(
                    "SePay webhook underpaid: Received %d VND (total %d VND) < required %d VND for reference='%s'.",
                    transfer_amount,
                    total_received,
                    tx.amount_vnd,
                    tx.reference_code,
                )
                await self.payment_repo.mark_transaction_needs_review(
                    transaction_id=tx.id,
                    amount_received_vnd=total_received,
                    review_reason="underpaid",
                    provider_payload=payload,
                )
                await self.payment_repo.update_webhook_event_status(
                    claimed.id,
                    status="needs_review",
                    outcome="underpaid",
                    transaction_id=tx.id,
                    user_id=tx.user_id,
                    error_message=f"Underpaid {transfer_amount} < {tx.amount_vnd}",
                )
                await self._safe_notify_admins(
                    sepay_transaction_id=sepay_transaction_id,
                    reference_code=tx.reference_code,
                    transfer_amount=transfer_amount,
                    review_reason="underpaid",
                )
                return WebhookProcessResult(
                    success=False,
                    processed=False,
                    status="needs_review",
                    outcome="underpaid",
                    message=f"Transfer amount {transfer_amount} VND is less than required {tx.amount_vnd} VND.",
                )

        # 2.6 Expiration & Grace period check (Rule 2.7)
        if not tx.subscription or not tx.subscription.plan_id:
            raise ValueError(f"Transaction {tx.id} has no valid subscription or plan_id.")

        # Dynamically query current plan price from database by tx.subscription.plan_id (Rule 2.7a: no hardcoding)
        plan = tx.subscription.plan or await self.payment_repo.get_plan_by_id(tx.subscription.plan_id)
        if not plan or plan.price_vnd is None:
            logger.error("Could not find subscription plan price for order reference='%s'.", tx.reference_code)
            await self.payment_repo.mark_transaction_needs_review(
                transaction_id=tx.id,
                amount_received_vnd=total_received,
                review_reason="missing_plan_price",
                provider_payload=payload,
            )
            await self.payment_repo.update_webhook_event_status(
                claimed.id,
                status="needs_review",
                outcome="missing_plan_price",
                transaction_id=tx.id,
                user_id=tx.user_id,
                error_message="Could not dynamically resolve plan price",
            )
            return WebhookProcessResult(
                success=False,
                processed=False,
                status="needs_review",
                outcome="missing_plan_price",
                message="Unable to resolve plan price for order.",
            )

        current_plan_price = plan.price_vnd
        tx_created_at = tx.created_at if tx.created_at.tzinfo else tx.created_at.replace(tzinfo=UTC)
        is_in_validity = (tx_date - tx_created_at) <= PAYMENT_ORDER_VALIDITY
        grace_period = PAYMENT_ORDER_VALIDITY + timedelta(days=self.settings.payment_expired_grace_days)
        is_in_grace = (tx_date - tx_created_at) <= grace_period

        overpaid_amount = max(0, total_received - tx.amount_vnd)
        review_reason: str | None = None
        outcome: str = "success"

        if not is_in_validity:
            if is_in_grace and transfer_amount >= current_plan_price:
                logger.info(
                    "SePay webhook order reference='%s' past 24h auto-activated within %d-day grace period.",
                    tx.reference_code,
                    self.settings.payment_expired_grace_days,
                )
                outcome = "grace_period_activation"
                if overpaid_amount > 0:
                    review_reason = "grace_period_activation_and_overpaid"
                else:
                    review_reason = "grace_period_activation"
            else:
                logger.warning(
                    "SePay webhook order reference='%s' expired past validity and grace period.",
                    tx.reference_code,
                )
                await self.payment_repo.mark_transaction_needs_review(
                    transaction_id=tx.id,
                    amount_received_vnd=total_received,
                    review_reason="order_expired",
                    provider_payload=payload,
                )
                await self.payment_repo.update_webhook_event_status(
                    claimed.id,
                    status="needs_review",
                    outcome="order_expired",
                    transaction_id=tx.id,
                    user_id=tx.user_id,
                    error_message="Order expired past 24h validity and grace period",
                )
                await self._safe_notify_admins(
                    sepay_transaction_id=sepay_transaction_id,
                    reference_code=tx.reference_code,
                    transfer_amount=transfer_amount,
                    review_reason="order_expired",
                )
                return WebhookProcessResult(
                    success=False,
                    processed=False,
                    status="needs_review",
                    outcome="order_expired",
                    message=f"Payment order '{tx.reference_code}' has expired.",
                )
        else:
            if overpaid_amount > 0:
                review_reason = "overpaid"
                outcome = "overpaid"

        # 2.7 Complete payment and activate subscription (Cumulative duration stacking)
        duration_days = plan.duration_days or 30
        await self.payment_repo.complete_payment_and_activate_subscription(
            transaction_id=tx.id,
            sepay_transaction_id=sepay_transaction_id,
            provider_payload=payload,
            duration_days=duration_days,
            amount_received_vnd=total_received,
            amount_overpaid_vnd=overpaid_amount,
            review_reason=review_reason,
            refund_status=("pending_refund" if overpaid_amount > 0 else None),
        )

        await self.payment_repo.update_webhook_event_status(
            claimed.id,
            status="processed",
            outcome=outcome,
            transaction_id=tx.id,
            user_id=tx.user_id,
        )

        if overpaid_amount > 0:
            await self._safe_notify_admins(
                sepay_transaction_id=sepay_transaction_id,
                reference_code=tx.reference_code,
                transfer_amount=overpaid_amount,
                review_reason="overpaid",
            )

        logger.info(
            "SePay webhook processed successfully: transaction_id=%s, sepay_transaction_id=%s, "
            "reference_code=%s, total_received=%d.",
            tx.id,
            sepay_transaction_id,
            tx.reference_code,
            total_received,
        )

        return WebhookProcessResult(
            success=True,
            processed=True,
            status="processed",
            outcome=outcome,
            message="SePay webhook processed and subscription activated successfully.",
        )

    async def reconcile_sepay_transactions(self, *, lookback_hours: int = 24) -> dict[str, Any]:
        """Pull recent SePay API v2 transactions to backfill any missed webhooks."""
        token = getattr(self.settings, "sepay_api_token", None)
        if not self.settings.payments_enabled or not token or not str(token).strip():
            return {
                "skipped": True,
                "fetched": 0,
                "matched": 0,
                "activated": 0,
                "already_completed": 0,
            }

        since_dt = (datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")) - timedelta(hours=lookback_hours)).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        rows = await self.payment_client.fetch_transactions(transaction_date_from=since_dt)

        matched = 0
        activated = 0
        already_completed = 0

        # Pre-parse rows and batch-fetch matching transactions in 1 IN query (P5.5 [M5])
        parsed_rows: list[tuple[dict[str, Any], Any, int, str]] = []
        for row in rows:
            api_id = row.get("id")
            if not api_id:
                continue

            raw_in = row.get("amount_in")
            raw_amt = row.get("transferAmount") or row.get("transfer_amount") or row.get("amount")
            try:
                if raw_in is not None:
                    amount_in = int(float(raw_in))
                elif (
                    str(row.get("transferType") or row.get("transfer_type") or "").strip().lower() == "in"
                    and raw_amt is not None
                ):
                    amount_in = int(float(raw_amt))
                else:
                    amount_in = 0
            except (ValueError, TypeError):
                continue

            if amount_in <= 0:
                continue

            ref_code = extract_reference_code(
                {
                    "code": row.get("code") or "",
                    "content": row.get("transaction_content") or row.get("content") or "",
                    "description": row.get("description") or "",
                }
            )
            if not ref_code:
                continue
            parsed_rows.append((row, api_id, amount_in, ref_code))

        tx_by_ref: dict[str, Any] = {}
        if parsed_rows:
            if (
                isinstance(self.payment_repo, PaymentRepository)
                and hasattr(self.payment_repo, "session")
            ):
                tx_by_ref = await self.payment_repo.get_transactions_by_references(
                    [r[3] for r in parsed_rows]
                )
            else:
                for _, _, _, rc in parsed_rows:
                    if rc not in tx_by_ref:
                        found = await self.payment_repo.get_transaction_by_reference(rc)
                        if found is not None:
                            tx_by_ref[rc] = found

        tx_snapshots: dict[str, tuple[str, Any, Any, int]] = {
            rc: (t.status, t.provider_payload, t.sepay_transaction_id, t.amount_vnd)
            for rc, t in tx_by_ref.items()
        }
        session = getattr(self.payment_repo, "session", None)
        can_commit = session is not None and callable(getattr(session, "commit", None))
        can_rollback = session is not None and callable(getattr(session, "rollback", None))

        for row, api_id, amount_in, ref_code in parsed_rows:
            tx_snap = tx_snapshots.get(ref_code)
            if not tx_snap:
                continue

            tx_status, tx_provider_payload, tx_sepay_id, tx_amount_vnd = tx_snap
            matched += 1
            api_tx_id = f"api_v2:{api_id}"
            row_ref = str(row.get("reference_number") or row.get("referenceCode") or "").strip()

            if tx_status == "completed":
                recorded_payload = tx_provider_payload if isinstance(tx_provider_payload, dict) else {}
                recorded_ref = str(
                    recorded_payload.get("referenceCode") or recorded_payload.get("reference_number") or ""
                ).strip()
                if str(tx_sepay_id or "").strip() == api_tx_id:
                    already_completed += 1
                    continue
                if recorded_ref and row_ref and recorded_ref == row_ref:
                    already_completed += 1
                    continue
                if (not recorded_ref or not row_ref) and amount_in == tx_amount_vnd:
                    already_completed += 1
                    continue

            normalized_payload: dict[str, Any] = {
                "id": api_tx_id,
                "transferType": "in",
                "transferAmount": amount_in,
                "code": row.get("code") or ref_code,
                "content": row.get("transaction_content") or row.get("content") or "",
                "description": row.get("description") or "",
                "accountNumber": row.get("account_number") or row.get("accountNumber") or "",
                "transactionDate": row.get("transaction_date") or row.get("transactionDate"),
                "referenceCode": row_ref or None,
                "source": "reconciliation",
                "sepay_api_id": str(api_id),
            }
            # Commit each transaction independently so a failure on a later row
            # cannot roll back previously activated subscriptions (R-3).
            try:
                res = await self.process_sepay_webhook(payload=normalized_payload, _skip_auth=True)
                if can_commit:
                    if session is None:
                        raise RuntimeError(
                            "Reconciliation commit requested without an active database session."
                        )
                    await session.commit()
            except Exception as exc:
                if can_rollback:
                    if session is None:
                        raise RuntimeError(
                            "Reconciliation rollback requested without an active database session."
                        )
                    await session.rollback()
                logger.error(
                    "SePay reconciliation error for api_tx_id=%s ref=%s: %s",
                    api_tx_id,
                    ref_code,
                    exc,
                )
                continue

            if res.processed and not res.deduplicated:
                activated += 1
            elif res.outcome == "already_completed":
                already_completed += 1

        return {
            "skipped": False,
            "fetched": len(rows),
            "matched": matched,
            "activated": activated,
            "already_completed": already_completed,
        }


def get_payment_service(
    payment_repo: Annotated[PaymentRepository, Depends(get_payment_repo)],
) -> PaymentService:
    """FastAPI dependency provider for PaymentService."""
    return PaymentService(payment_repo=payment_repo)

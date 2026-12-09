"""Pydantic request and response schemas for payments API."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class CreatePaymentQRRequest(BaseModel):
    """Request payload for creating a payment QR code."""

    plan_code: str = Field(default="pro", description="Target subscription plan code (e.g. 'pro').")


class PaymentQRData(BaseModel):
    """Payment order and VietQR details."""

    payment_id: uuid.UUID
    reference_code: str
    amount_vnd: int
    qr_url: str
    account_number: str
    bank_name: str
    status: str


class PaymentQRResponse(BaseModel):
    """Standardized response envelope for payment QR creation."""

    success: bool = True
    data: PaymentQRData
    message: str = "Payment QR code generated successfully."


class PaymentStatusData(BaseModel):
    """Payment order polling status."""

    payment_id: uuid.UUID
    reference_code: str
    amount_vnd: int
    status: str
    paid_at: datetime | None = None
    plan_code: str = "pro"


class PaymentStatusResponse(BaseModel):
    """Standardized response envelope for payment status inquiries."""

    success: bool = True
    data: PaymentStatusData
    message: str = "Payment status retrieved successfully."


class WebhookResultData(BaseModel):
    """Webhook execution result flag and status outcome."""

    processed: bool
    status: str | None = None
    outcome: str | None = None


class WebhookResponse(BaseModel):
    """Standardized response envelope for SePay webhook event."""

    success: bool = True
    data: WebhookResultData
    message: str = "Webhook processed successfully."


__all__ = [
    "CreatePaymentQRRequest",
    "PaymentQRData",
    "PaymentQRResponse",
    "PaymentStatusData",
    "PaymentStatusResponse",
    "WebhookResultData",
    "WebhookResponse",
]

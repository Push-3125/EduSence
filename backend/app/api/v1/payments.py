"""Payments REST API router for VietQR generation, status polling, and SePay webhooks."""

from __future__ import annotations

import json
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Request, status
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.security import get_current_active_user
from app.schemas.payments import (
    CreatePaymentQRRequest,
    PaymentQRData,
    PaymentQRResponse,
    PaymentStatusData,
    PaymentStatusResponse,
    WebhookResponse,
    WebhookResultData,
)
from app.services.auth_service import UserDTO
from app.services.payment_service import (
    PaymentAuthenticationError,
    PaymentFeatureDisabledError,
    PaymentNotFoundError,
    PaymentService,
    PaymentValidationError,
    WebhookProcessResult,
    get_payment_service,
)

router = APIRouter(prefix="/api/v1/payments", tags=["payments"])


# ---------------------------------------------------------------------------
# ASGI Streaming Limit Middleware for Webhooks
# ---------------------------------------------------------------------------


class WebhookPayloadLimitMiddleware:
    """ASGI streaming middleware enforcing a 64KB body size limit for webhook endpoints.

    Evaluates Content-Length early if present, and streams chunks with cumulative byte counting
    to immediately reject oversized requests (413) even when Content-Length is missing or chunked.
    """

    def __init__(
        self,
        app: Any,
        max_bytes: int = 65536,
        path_prefix: str = "/api/v1/payments/sepay/webhook",
    ) -> None:
        self.app = app
        self.max_bytes = max_bytes
        self.path_prefix = path_prefix

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http" or not scope.get("path", "").startswith(self.path_prefix):
            await self.app(scope, receive, send)
            return

        content_length: int | None = None
        for name, val in scope.get("headers", []):
            if name.lower() == b"content-length":
                try:
                    content_length = int(val.decode("latin1"))
                except ValueError:
                    pass
                break

        received_bytes = 0

        async def limited_receive() -> dict[str, Any]:
            nonlocal received_bytes
            if content_length is not None and content_length > self.max_bytes:
                raise StarletteHTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail="Payload exceeds maximum limit (64KB).",
                )
            message = await receive()
            if message.get("type") == "http.request":
                body = message.get("body", b"")
                received_bytes += len(body)
                if received_bytes > self.max_bytes:
                    raise StarletteHTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail="Payload exceeds maximum limit (64KB).",
                    )
            return message

        await self.app(scope, limited_receive, send)


# ---------------------------------------------------------------------------
# Request & Response Schemas
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Router Endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/create-qr",
    response_model=PaymentQRResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create VietQR payment order",
)
async def create_payment_qr(
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    service: Annotated[PaymentService, Depends(get_payment_service)],
    request_data: CreatePaymentQRRequest | None = None,
) -> PaymentQRResponse:
    """Create a pending subscription order and VietQR payment URL for the authenticated user."""
    plan_code = request_data.plan_code if request_data else "pro"
    try:
        order = await service.create_payment_qr(user_id=current_user.id, plan_code=plan_code)
    except PaymentFeatureDisabledError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(e),
        ) from e
    except PaymentValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e

    return PaymentQRResponse(
        data=PaymentQRData(
            payment_id=order.payment_id,
            reference_code=order.reference_code,
            amount_vnd=order.amount_vnd,
            qr_url=order.qr_url,
            account_number=order.account_number,
            bank_name=order.bank_name,
            status=order.status,
        )
    )


@router.get(
    "/{payment_id}/status",
    response_model=PaymentStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Poll payment order status",
)
async def get_payment_status(
    payment_id: Annotated[uuid.UUID, Path(description="Payment transaction ID")],
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    service: Annotated[PaymentService, Depends(get_payment_service)],
) -> PaymentStatusResponse:
    """Poll transaction status with strict tenant isolation (user owns transaction)."""
    try:
        dto = await service.get_payment_status(user_id=current_user.id, payment_id=payment_id)
    except PaymentNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        ) from e

    return PaymentStatusResponse(
        data=PaymentStatusData(
            payment_id=dto.payment_id,
            reference_code=dto.reference_code,
            amount_vnd=dto.amount_vnd,
            status=dto.status,
            paid_at=dto.paid_at,
            plan_code=dto.plan_code,
        )
    )


@router.post(
    "/sepay/webhook",
    response_model=WebhookResponse,
    status_code=status.HTTP_200_OK,
    summary="Receive and verify SePay bank transfer webhook",
)
async def handle_sepay_webhook(
    request: Request,
    service: Annotated[PaymentService, Depends(get_payment_service)],
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
    x_sepay_signature: Annotated[str | None, Header(alias="X-SePay-Signature")] = None,
    x_sepay_timestamp: Annotated[str | None, Header(alias="X-SePay-Timestamp")] = None,
) -> WebhookResponse:
    """Process SePay payment gateway webhook notification."""
    raw_body = await request.body()
    try:
        payload = json.loads(raw_body)
    except (ValueError, UnicodeDecodeError) as exc:
        try:
            service.verify_webhook_auth(
                authorization,
                raw_body=raw_body,
                signature_header=x_sepay_signature,
                timestamp_header=x_sepay_timestamp,
            )
        except PaymentAuthenticationError as auth_err:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=str(auth_err),
            ) from auth_err
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON webhook payload.",
        ) from exc

    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Webhook payload must be a JSON object.",
        )

    headers_dict = dict(request.headers)
    try:
        res: WebhookProcessResult = await service.process_sepay_webhook(
            payload=payload,
            auth_header=authorization,
            headers=headers_dict,
            raw_body=raw_body,
            signature_header=x_sepay_signature,
            timestamp_header=x_sepay_timestamp,
        )
    except PaymentAuthenticationError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
        ) from e
    except PaymentValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e

    return WebhookResponse(
        success=res.success,
        data=WebhookResultData(
            processed=res.processed,
            status=res.status,
            outcome=res.outcome,
        ),
        message=res.message or (
            "SePay webhook processed and subscription activated successfully."
            if res.processed
            else f"Webhook received with status: {res.status}."
        ),
    )

"""External service clients for EduSense backend (Figure 7 / §4.3.2.2)."""

from app.clients.ai_client import (
    INTERNAL_SERVICE_TOKEN_HEADER,
    AIRequestClient,
    AIServiceClientError,
    get_ai_client,
    set_ai_client,
)
from app.clients.payment_client import (
    PaymentClientAuthError,
    SePayPaymentClient,
    get_payment_client,
)
from app.clients.queue_client import (
    TaskQueueClient,
    get_queue_client,
)
from app.clients.storage_client import (
    BucketNotFoundError,
    FileNotFoundStorageError,
    MinIOStorageClient,
    StorageClient,
    StorageConnectionError,
    StorageError,
    get_storage_client,
    set_storage_client,
)

__all__ = [
    "AIRequestClient",
    "AIServiceClientError",
    "BucketNotFoundError",
    "FileNotFoundStorageError",
    "INTERNAL_SERVICE_TOKEN_HEADER",
    "MinIOStorageClient",
    "PaymentClientAuthError",
    "SePayPaymentClient",
    "StorageClient",
    "StorageConnectionError",
    "StorageError",
    "TaskQueueClient",
    "get_ai_client",
    "get_payment_client",
    "get_queue_client",
    "get_storage_client",
    "set_ai_client",
    "set_storage_client",
]

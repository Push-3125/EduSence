"""EduSense Providers Shared Package (v1.5.0 — Architecture Design Figure 3, 5, 9).

Used EXCLUSIVELY by AI Service and Background Worker:
- Unified multi-provider LLM & Embedding Adapter (Gemini, DeepSeek, Jev AI, Ollama, NotebookLM, Local Dense E5).
- Centralized UsageLogger recording tokens & cost of every AI provider call.
"""

__version__ = "1.5.0"

from app.providers.circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerOpenError,
    CircuitState,
)
from app.providers.embedding_adapter import (
    EmbeddingAdapter,
    EmbeddingAdapterError,
    EmbeddingConfigurationError,
    EmbeddingProviderError,
    get_embedding_adapter,
)
from app.providers.gemini_adapter import (
    ChatMessage,
    GeminiAdapter,
    GeminiAdapterError,
    GeminiCircuitOpenError,
    GeminiConfigurationError,
    GeminiRateLimitError,
    GeminiResponse,
    GeminiTimeoutError,
    get_gemini_adapter,
)
from app.providers.usage_logger import (
    AIUsageLogger,
    ModelPricing,
    calculate_cost,
    get_ai_usage_logger,
    get_model_pricing,
    sanitize_error_message,
)

__all__ = [
    "AIUsageLogger",
    "ChatMessage",
    "CircuitBreaker",
    "CircuitBreakerOpenError",
    "CircuitState",
    "EmbeddingAdapter",
    "EmbeddingAdapterError",
    "EmbeddingConfigurationError",
    "EmbeddingProviderError",
    "GeminiAdapter",
    "GeminiAdapterError",
    "GeminiCircuitOpenError",
    "GeminiConfigurationError",
    "GeminiRateLimitError",
    "GeminiResponse",
    "GeminiTimeoutError",
    "ModelPricing",
    "__version__",
    "calculate_cost",
    "get_ai_usage_logger",
    "get_embedding_adapter",
    "get_gemini_adapter",
    "get_model_pricing",
    "sanitize_error_message",
]

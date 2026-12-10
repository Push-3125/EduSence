"""EduSense Core Shared Package (v1.5.0 — Architecture Design Figure 3).

Provides versioned cross-cutting DTOs, configuration, protocols, and error contracts
shared across API Backend, AI Service, Background Worker, Scheduler, and Providers.
"""

__version__ = "1.5.0"

from app.core.interfaces import (
    EmbeddingAdapterProtocol,
    JevAdapterProtocol,
    LLMAdapterProtocol,
    NotebookLMProviderProtocol,
    TokenBudgetProtocol,
    UsageLoggerProtocol,
)

__all__ = [
    "EmbeddingAdapterProtocol",
    "JevAdapterProtocol",
    "LLMAdapterProtocol",
    "NotebookLMProviderProtocol",
    "TokenBudgetProtocol",
    "UsageLoggerProtocol",
    "__version__",
]

"""RAG modules for EduSense AI Service (C4 Level 3 Figure 5 & Level 4 Figure 12).

Strictly separates Retrieval, Prompt Construction, and Generation + Grounding.
"""

from app.ai_service.rag.generation import GenerationModule
from app.ai_service.rag.prompt_builder import PromptBuilder
from app.ai_service.rag.retrieval import RetrievalModule

__all__ = [
    "GenerationModule",
    "PromptBuilder",
    "RetrievalModule",
]

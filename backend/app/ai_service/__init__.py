"""Isolated EduSense AI Service package (Uvicorn port 8001, internal network only)."""

from app.ai_service.main import app, create_ai_service_app

__all__ = ["app", "create_ai_service_app"]

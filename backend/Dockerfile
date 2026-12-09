# ==============================================================================
# Multi-stage, Multi-target Dockerfile for EduSense Python Services (Python 3.12)
# Architecture Design v1.5 (§4.2, §4.5):
#   - target: ai-service   (edusense-ai:8001 — isolated internal AI Service)
#   - target: worker       (edusense-worker — Celery Background Worker)
#   - target: beat         (edusense-beat — Celery Beat Scheduler)
#   - target: api-backend  (edusense-backend:8000 — default stage, API Backend)
# ==============================================================================

# Stage 1: Build virtual environment and install dependencies
FROM python:3.12-slim AS builder

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip setuptools wheel && \
    pip install --no-cache-dir -r requirements.txt


# Stage 2: Minimal shared runtime base with unprivileged user
FROM python:3.12-slim AS runtime-base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH" \
    FASTEMBED_CACHE_PATH="/app/.fastembed_cache"

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd -g 10001 appgroup && \
    useradd -u 10001 -g appgroup -s /bin/bash -m appuser && \
    mkdir -p /app/.fastembed_cache && \
    chown -R appuser:appgroup /app/.fastembed_cache

COPY --from=builder /opt/venv /opt/venv
COPY --chown=appuser:appgroup . /app

USER appuser


# Target A: Isolated AI Service (port 8001, internal network only)
FROM runtime-base AS ai-service
EXPOSE 8001
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8001/health', timeout=3)" || exit 1
CMD ["sh", "-c", "uvicorn app.ai_service.main:app --host 0.0.0.0 --port 8001 --workers ${AI_SERVICE_CONCURRENCY:-2}"]


# Target B: Asynchronous Background Worker (Celery)
FROM runtime-base AS worker
CMD ["celery", "-A", "app.worker.celery_app", "worker", "--loglevel=info", "-Q", "default,documents,summaries,emails,subscriptions,ollama", "-c", "2"]


# Target C: Periodic Scheduler (Celery Beat)
FROM runtime-base AS beat
CMD ["celery", "-A", "app.worker.celery_app", "beat", "--loglevel=info", "-s", "/tmp/celerybeat-schedule"]


# Target D (Default): API Backend Gateway (port 8000)
FROM runtime-base AS api-backend
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=3)" || exit 1
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers ${WEB_CONCURRENCY:-2} --proxy-headers --forwarded-allow-ips=\"${FORWARDED_ALLOW_IPS:-127.0.0.1}\""]

# Stage 1: Build frontend static bundle
FROM node:20-alpine AS frontend-builder
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
ENV VITE_API_BASE_URL=""
RUN npm run build

# Stage 2: Python backend + baked search index + non-root runtime
FROM python:3.13-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000 \
    APP_ENV=production \
    EMBEDDING_PROVIDER=local

WORKDIR /app

COPY backend/pyproject.toml backend/
COPY backend/app backend/app
RUN pip install --upgrade pip && pip install ./backend

COPY config/ config/
COPY data/sources/ data/sources/
COPY scripts/build_index.py scripts/validate_manifest.py scripts/cleanup_logs.py scripts/backup_db.py scripts/smoke_test.py scripts/
COPY --from=frontend-builder /build/frontend/dist frontend/dist/

# Bake verified stable knowledge base index at image build time for fast cold start.
RUN python scripts/validate_manifest.py && python scripts/build_index.py --provider local

RUN groupadd --system appgroup && useradd --system --gid appgroup --home /app appuser \
    && chown -R appuser:appgroup /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; port = os.environ.get('PORT', '8000'); urllib.request.urlopen(f'http://127.0.0.1:{port}/api/health', timeout=4)"

CMD ["sh", "-c", "uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port ${PORT:-8000}"]

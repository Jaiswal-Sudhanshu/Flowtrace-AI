# Stage 1: Reproducible production frontend bundle
FROM node:22.14.0-alpine3.21 AS frontend-builder

WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# Stage 2: Pinned Python 3.12 runtime serving FastAPI + production React UI
FROM python:3.12.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=10000 \
    FLOWTRACE_ENV=production \
    FLOWTRACE_API_HOST=0.0.0.0 \
    FLOWTRACE_FRONTEND_DIST=/app/frontend/dist \
    FLOWTRACE_AUTO_RESTORE_SUBMISSION=true

WORKDIR /app

# Minimal system fonts required by resvg for deterministic SVG text rasterization
RUN apt-get update && apt-get install -y --no-install-recommends \
    fontconfig \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# Install pinned production Python dependencies cleanly without dev tools
COPY requirements-prod.txt pyproject.toml README.md ./
RUN pip install --no-cache-dir -r requirements-prod.txt

COPY configs ./configs
COPY src ./src
RUN pip install --no-cache-dir --no-deps .

# Bake datasets, reports, sanitized historical submission records, and built frontend
COPY datasets ./datasets
COPY reports ./reports
COPY submission/experiments ./submission/experiments
COPY --from=frontend-builder /frontend/dist /app/frontend/dist

# Create writable runtime directory for fresh SQLite persistence and run non-root
RUN mkdir -p /app/experiments && \
    groupadd --system flowtrace && \
    useradd --system --gid flowtrace --home-dir /app --shell /usr/sbin/nologin flowtrace && \
    chown -R flowtrace:flowtrace /app

USER flowtrace

EXPOSE 10000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; port = os.environ.get('PORT', '10000'); urllib.request.urlopen(f'http://127.0.0.1:{port}/api/health', timeout=3)"

CMD ["sh", "-c", "exec uvicorn flowtrace.api.app:app --host 0.0.0.0 --port ${PORT:-10000}"]

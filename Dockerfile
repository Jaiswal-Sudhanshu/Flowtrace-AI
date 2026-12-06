# Stage 1: Reproducible production frontend bundle (no dev artifacts in final image)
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
    FLOWTRACE_ENV=production \
    FLOWTRACE_API_HOST=0.0.0.0 \
    FLOWTRACE_API_PORT=8000 \
    FLOWTRACE_FRONTEND_DIST=/app/frontend/dist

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

# Bake sample benchmark datasets, SQLite persistence, reports, and built frontend
COPY datasets ./datasets
COPY experiments ./experiments
COPY reports ./reports
COPY --from=frontend-builder /frontend/dist /app/frontend/dist

# Non-root runtime user
RUN groupadd --system flowtrace && \
    useradd --system --gid flowtrace --home-dir /app --shell /usr/sbin/nologin flowtrace && \
    chown -R flowtrace:flowtrace /app

USER flowtrace

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)"

CMD ["uvicorn", "flowtrace.api.app:app", "--host", "0.0.0.0", "--port", "8000"]

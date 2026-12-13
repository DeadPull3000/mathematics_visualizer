# syntax=docker/dockerfile:1
# Mathematical Discovery Engine - backend image
# The build context is math-discovery-engine/, the uv workspace root, as docker-compose.yml sets it:
#   docker build -f backend/Dockerfile .
# backend/Dockerfile.dockerignore lists the files the build can see.

# ---- Build: install the locked dependencies, mde and mathcore into /app/.venv ----
FROM python:3.13-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:0.11.1 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /app

# Dependencies first, so code changes don't invalidate this layer. The workspace and member metadata
# are all uv needs to install the locked third-party packages of the backend and of mathcore.
COPY pyproject.toml uv.lock .python-version ./
COPY backend/pyproject.toml backend/
COPY mathcore/pyproject.toml mathcore/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --package math-discovery-engine --no-install-workspace

# Then both members, built and installed as regular packages: the runtime image has no source tree.
COPY backend/src backend/src
COPY mathcore/src mathcore/src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --package math-discovery-engine --no-editable

# ---- Runtime: the virtual environment only, run as an unprivileged user ----
FROM python:3.13-slim AS runtime
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 1001 mde \
    && useradd --uid 1001 --gid mde --no-create-home --shell /usr/sbin/nologin mde \
    && mkdir -p /app/data \
    && chown mde:mde /app/data

WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    MDE_DATA_DIR=/app/data
# One thread per BLAS/OpenMP pool from the first import on: the per-CPU defaults oversubscribe the host (mathcore/threads.py).
ENV OPENBLAS_NUM_THREADS=1 \
    OMP_NUM_THREADS=1 \
    MKL_NUM_THREADS=1

USER mde
EXPOSE 8000
VOLUME ["/app/data"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --start-interval=2s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"]

CMD ["uvicorn", "mde.app:app", "--host", "0.0.0.0", "--port", "8000"]

# Worker image for the managed workflow deployment.
# Build context is the repository root; the deployment uses the dockerfile
# path studio/client/Dockerfile.
FROM ghcr.io/astral-sh/uv:0.11-debian-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates \
 && rm -rf /var/lib/apt/lists/*

ENV UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_INSTALL_DIR=/opt/python \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app
COPY studio/client/pyproject.toml studio/client/uv.lock ./
COPY studio/client/src ./src
RUN uv sync --frozen --no-dev \
 && useradd --create-home --shell /usr/sbin/nologin worker \
 && chown -R worker:worker /app

USER worker

CMD ["python", "-m", "worker.entrypoints.worker"]

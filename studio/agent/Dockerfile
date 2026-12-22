# Agent worker image for `mistral agents deploy` (builds the pushed commit).
# Shape follows the Dockerfile the deploy generates; the agent itself runs its
# tools in a separate MistralSandbox, so this image only needs the SDK.
FROM ghcr.io/astral-sh/uv:0.11-debian-slim

# The agent checks the TLS certificates of Mistral's servers against the
# system CA certificates, which the base image does not ship.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates \
 && rm -rf /var/lib/apt/lists/*

ENV UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_INSTALL_DIR=/opt/python \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app
COPY . .
RUN uv sync --frozen --no-dev \
 && useradd --create-home --shell /usr/sbin/nologin agent \
 && chown -R agent:agent /app

USER agent

CMD ["agents", "run-worker"]

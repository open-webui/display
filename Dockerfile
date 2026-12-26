FROM --platform=$BUILDPLATFORM node:22-bookworm-slim AS frontend
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY svelte.config.js tsconfig.json vite.config.ts ./
COPY src/ src/
RUN npm run check && npm run build

FROM python:3.12-alpine AS base
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY odisplay/ odisplay/
COPY --from=frontend /app/odisplay/build ./odisplay/build
ENV PATH="/app/.venv/bin:$PATH"
RUN mkdir /app/data && chown 10001:10001 /app/data
EXPOSE 8000
HEALTHCHECK --interval=30s --start-period=5s --timeout=5s CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/', timeout=3).close()"]

FROM base AS mcp
RUN --mount=from=ghcr.io/astral-sh/uv:0.14.0,source=/uv,target=/bin/uv \
    uv sync --locked --no-dev --no-cache --extra mcp
USER 10001:10001
CMD ["odisplay", "mcp", "--transport", "streamable-http"]

FROM base AS default
RUN --mount=from=ghcr.io/astral-sh/uv:0.14.0,source=/uv,target=/bin/uv \
    uv sync --locked --no-dev --no-cache
USER 10001:10001
CMD ["odisplay", "run"]

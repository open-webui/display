FROM --platform=$BUILDPLATFORM node:22-bookworm-slim AS frontend
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY svelte.config.js tsconfig.json vite.config.ts ./
COPY src/ src/
COPY static/ static/
RUN npm run check && npm run build

FROM python:3.12-alpine AS default
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY oportal/ oportal/
COPY --from=frontend /app/oportal/build ./oportal/build
ENV PATH="/app/.venv/bin:$PATH"
RUN mkdir /app/data && chown 10001:10001 /app/data
EXPOSE 8000
HEALTHCHECK --interval=30s --start-period=5s --timeout=5s CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/', timeout=3).close()"]

RUN --mount=from=ghcr.io/astral-sh/uv:0.14.0,source=/uv,target=/bin/uv \
    uv sync --locked --no-dev --no-cache --extra postgres
USER 10001:10001
CMD ["oportal"]

FROM alpine:3.22 AS launcher
RUN apk add --no-cache gcc musl-dev
COPY docker/chromium.c .
RUN gcc -Os -static -Wall -Werror -o /portal-chromium chromium.c

# Draws image screens for devices without a browser. Published as :chromium.
FROM default AS chromium
USER root
RUN apk add --no-cache chromium-headless-shell font-noto font-noto-emoji && chmod 700 /app/data
RUN --mount=from=ghcr.io/astral-sh/uv:0.14.0,source=/uv,target=/bin/uv \
    uv sync --locked --no-dev --no-cache --extra postgres --extra cast
COPY --from=launcher --chown=0:10001 --chmod=4750 /portal-chromium /usr/local/bin/portal-chromium
ENV PORTAL_CHROMIUM=/usr/local/bin/portal-chromium PORTAL_CHROMIUM_ISOLATED=1
USER 10001:10001

# Compatibility target for existing builds.
FROM default AS mcp

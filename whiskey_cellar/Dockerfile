# https://contributors.home-assistant.io/apps/guides/dockerfile/
ARG BUILD_FROM=ghcr.io/home-assistant/base-python:3.14-alpine3.24

# --- Stage 1: build the Svelte frontend to static files -----------------------
# Runs on the build machine's own architecture: the output is plain HTML/JS/CSS.
FROM --platform=$BUILDPLATFORM node:24-alpine AS frontend
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# --- Stage 2: the app image Home Assistant runs --------------------------------
FROM ${BUILD_FROM}
ARG BUILD_VERSION=dev

WORKDIR /opt/whiskey_cellar/backend
# Exact, hash-checked dependency versions exported from uv.lock.
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir --require-hashes -r requirements.txt
COPY backend/app ./app
COPY --from=frontend /src/dist /opt/whiskey_cellar/static
COPY CHANGELOG.md /opt/whiskey_cellar/CHANGELOG.md
COPY rootfs /

ENV APP_VERSION=${BUILD_VERSION} \
    STATIC_DIR=/opt/whiskey_cellar/static \
    CHANGELOG_FILE=/opt/whiskey_cellar/CHANGELOG.md \
    PYTHONUNBUFFERED=1

LABEL \
    org.opencontainers.image.title="Home Assistant App: Whiskykeller / Whiskey Cellar" \
    org.opencontainers.image.description="Whiskey inventory with 3D bottles, fill levels, tastings and AI whiskey suggestions" \
    org.opencontainers.image.source="https://github.com/lauromaurer/ha-whiskey-cellar" \
    org.opencontainers.image.licenses="MIT"

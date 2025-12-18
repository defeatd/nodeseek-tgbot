# syntax=docker/dockerfile:1

# Debian runtime image with Playwright support.
# This image supports both HTTP fulltext fetching and browser fallback.

ARG PYTHON_VERSION=3.11

FROM python:${PYTHON_VERSION}-slim-bookworm AS builder

# Build deps for wheels (selectolax has native extensions)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    python3-dev \
    libffi-dev \
    libssl-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /wheels

COPY requirements.txt requirements-playwright.txt ./
RUN python -m pip install --upgrade pip \
  && pip wheel --no-cache-dir --wheel-dir /wheels -r requirements-playwright.txt


FROM python:${PYTHON_VERSION}-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Install Playwright system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 \
    libnss3 \
    libnspr4 \
    libdbus-1-3 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libxkbcommon0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libasound2 \
    libpango-1.0-0 \
    libcairo2 \
    libatspi2.0-0 \
    libx11-xcb1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system app \
    && useradd --system --gid app app

WORKDIR /app

COPY --from=builder /wheels /wheels
COPY requirements.txt requirements-playwright.txt ./
RUN python -m pip install --no-cache-dir --no-index --find-links=/wheels -r requirements-playwright.txt \
  && rm -rf /wheels

# Install Playwright Chromium browser
RUN playwright install chromium \
    && chown -R app:app /root/.cache || true

COPY nodeseek_bot ./nodeseek_bot
COPY rules ./rules
COPY README.md ./README.md

# Create writable dirs (can be bind-mounted)
RUN mkdir -p /app/data /app/logs \
  && chown -R app:app /app

# Move Playwright browser cache to app user accessible location
ENV PLAYWRIGHT_BROWSERS_PATH=/app/.playwright
RUN mkdir -p /app/.playwright \
    && playwright install chromium \
    && chown -R app:app /app/.playwright

USER app

# Default metrics bind for containers (can be overridden by env)
ENV METRICS_BIND=0.0.0.0 \
    ALLOW_BROWSER_FALLBACK=true

EXPOSE 9108

CMD ["python", "-m", "nodeseek_bot"]

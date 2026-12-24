# One image: the built interface and the server that serves it.
FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npx vite build

FROM python:3.13-slim AS deps
RUN pip install --no-cache-dir --root-user-action=ignore "uv>=0.8,<1"
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev

FROM python:3.13-slim
RUN useradd --system --uid 10001 --home /app orbit && mkdir -p /data && chown orbit /data
WORKDIR /app
COPY --from=deps /app/.venv ./.venv
COPY backend/orbit ./orbit
COPY backend/migrations ./migrations
COPY backend/alembic.ini ./
COPY backend/start.sh ./
COPY samples ./samples
COPY --from=web /web/dist ./web
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 ORBIT_DATA_DIR=/data ORBIT_STATIC_DIR=/app/web
USER orbit
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=4s --start-period=25s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/health', timeout=3)"]
CMD ["sh", "./start.sh"]

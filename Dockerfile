# syntax=docker/dockerfile:1

FROM ghcr.io/astral-sh/uv:0.13-python3.12-trixie-slim AS build
WORKDIR /build
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv
# Only the dependencies: the paths of the project are relative to its folder.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

FROM python:3.12-slim-trixie
ENV PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1 APP_HOST=0.0.0.0
WORKDIR /app
# New named volumes copy the owner of the folder.
RUN useradd --system --uid 10001 --user-group --no-create-home app \
    && mkdir -p logs data/photos && chown -R app:app logs data
COPY --from=build /opt/venv /opt/venv
COPY alembic.ini ./
COPY alembic ./alembic
COPY src ./src
USER app
EXPOSE 8000
# Any answer below 500 proves that the process is alive: a public
# TRUSTED_HOST_ALLOWED_HOSTS rejects this internal request with 400.
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s \
    CMD ["python", "-c", "import http.client, os, sys; c = http.client.HTTPConnection('127.0.0.1', int(os.environ.get('APP_PORT') or 8000), timeout=4); c.request('GET', '/health'); sys.exit(c.getresponse().status >= 500)"]
CMD ["python", "-m", "src.app"]

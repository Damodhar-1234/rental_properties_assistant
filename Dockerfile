# syntax=docker/dockerfile:1
# Targets: `api` (small) and `worker` (adds CrewAI).
FROM python:3.13-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.8.11 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./

FROM build AS build-api
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --no-editable

FROM build AS build-worker
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --extra worker --no-install-project
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --extra worker --no-editable

FROM python:3.13-slim AS runtime
RUN useradd --uid 10001 --create-home app
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
WORKDIR /app
USER 10001

FROM runtime AS worker
COPY --from=build-worker /app/.venv /app/.venv
EXPOSE 9000
CMD ["python", "-m", "rental_assistant.worker"]

FROM runtime AS api
COPY --from=build-api /app/.venv /app/.venv
EXPOSE 8000
# One process per container; scale with replicas. Access logs come from the app, as JSON.
CMD ["uvicorn", "rental_assistant.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--backlog", "4096", "--timeout-keep-alive", "75", "--timeout-graceful-shutdown", "20"]

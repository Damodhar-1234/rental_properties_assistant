"""HTTP API. It only talks to Redis, so any replica can serve any request."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import FastAPI, HTTPException, Path, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from redis.exceptions import RedisError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware

from . import __version__
from .auth import Authenticator, CurrentUser
from .observability import QUEUE_DEPTH, SEARCHES, ObservabilityMiddleware, configure_logging
from .schemas import Search, SearchRequest
from .settings import Settings, get_settings
from .store import LimitExceeded, QueueFull, Store, connect

logger = logging.getLogger(__name__)


def error(
    request: Request, status: int, code: str, headers: dict[str, str] | None = None, **extra: Any
) -> JSONResponse:
    body = {"code": code, "request_id": request.state.request_id, **extra}
    return JSONResponse({"error": body}, status, headers)


def create_app(settings: Settings | None = None, store: Store | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    store = store or Store(connect(settings), settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await store.redis.aclose(close_connection_pool=True)

    production = settings.environment == "production"
    app = FastAPI(
        title="Rental Assistant API",
        version=__version__,
        lifespan=lifespan,
        docs_url=None if production else "/docs",
        redoc_url=None,
        openapi_url=None if production else "/openapi.json",
    )
    app.state.authenticator = Authenticator(settings)
    app.add_middleware(GZipMiddleware, minimum_size=1000)
    if not production:
        # Lets the Expo web preview call the API, from this PC or a phone on the same Wi-Fi.
        # Native apps do not use CORS.
        app.add_middleware(
            CORSMiddleware,
            allow_origin_regex=r"http://(localhost|192\.168\.\d{1,3}\.\d{1,3}):8081",
            allow_methods=["GET", "POST"],
            allow_headers=["Authorization", "Content-Type"],
            expose_headers=["Retry-After"],
        )
    app.add_middleware(ObservabilityMiddleware)

    poll_after = {"Retry-After": str(settings.poll_interval_seconds)}

    @app.post(
        "/v1/searches",
        response_model=Search,
        status_code=202,
        responses={200: {"model": Search, "description": "Answered from cache"}},
    )
    async def create_search(query: SearchRequest, user: CurrentUser, response: Response) -> Search:
        await store.limit_requests(user)
        search, reused = await store.submit(query, user)
        SEARCHES.labels("reused" if reused else "fresh").inc()
        response.headers["Location"] = f"/v1/searches/{search.id}"
        response.headers["Cache-Control"] = "no-store"
        if search.finished:
            response.status_code = 200
        else:
            response.headers.update(poll_after)
        return search

    @app.get("/v1/searches/{search_id}", response_model=Search)
    async def get_search(
        search_id: Annotated[str, Path(pattern="^[0-9a-f]{32}$")],
        user: CurrentUser,
        request: Request,
        response: Response,
    ) -> Search | Response:
        # Ids are random and unguessable, and identical questions share one search.
        search = await store.get(search_id)
        if search is None:
            raise HTTPException(404, detail="search_not_found")
        if not search.finished:
            response.headers.update({"Cache-Control": "no-store", **poll_after})
            return search
        # Finished searches never change, so the app can revalidate without a re-download.
        headers = {
            "ETag": f'W/"{search.id}-{search.status}"',
            "Cache-Control": "private, max-age=300",
        }
        if request.headers.get("if-none-match") == headers["ETag"]:
            return Response(status_code=304, headers=headers)
        response.headers.update(headers)
        return search

    # Operational endpoints. The ingress publishes only /v1, so these stay internal.
    @app.get("/livez", include_in_schema=False)
    async def livez() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz", include_in_schema=False)
    async def readyz() -> dict[str, str]:
        await store.redis.ping()
        return {"status": "ok"}

    @app.get("/internal/queue", include_in_schema=False)
    async def queue() -> dict[str, int]:
        """Read by KEDA to scale workers."""
        return {"depth": await store.queue_depth()}

    @app.get("/metrics", include_in_schema=False)
    async def metrics() -> Response:
        QUEUE_DEPTH.set(await store.queue_depth())
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = str(exc.detail).lower().replace(" ", "_")
        return error(request, exc.status_code, code, dict(exc.headers or {}))

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        fields = [
            {"field": ".".join(map(str, e["loc"][1:])), "message": e["msg"]} for e in exc.errors()
        ]
        return error(request, 422, "invalid_request", fields=fields)

    @app.exception_handler(LimitExceeded)
    async def limited(request: Request, exc: LimitExceeded) -> JSONResponse:
        return error(request, 429, exc.code, {"Retry-After": str(exc.retry_after)})

    @app.exception_handler(QueueFull)
    async def queue_full(request: Request, _: QueueFull) -> JSONResponse:
        return error(request, 503, "busy", {"Retry-After": "30"})

    @app.exception_handler(RedisError)
    async def redis_down(request: Request, exc: RedisError) -> JSONResponse:
        logger.error("redis unavailable: %s", exc)
        return error(request, 503, "unavailable", {"Retry-After": "5"})

    @app.exception_handler(Exception)
    async def unexpected(request: Request, _: Exception) -> JSONResponse:
        return error(request, 500, "internal_error")  # Starlette logs the traceback

    return app

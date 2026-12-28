"""Tests use a real Redis (TEST_REDIS_URL), because the Lua scripts and queue are the point."""

import os
import time
from collections.abc import AsyncIterator

import httpx
import jwt
import pytest

from rental_assistant.api import create_app
from rental_assistant.schemas import SearchRequest
from rental_assistant.settings import Settings
from rental_assistant.store import Store, connect

SECRET = "test-secret-that-is-at-least-32-bytes"
BASE_URL = os.environ.get("TEST_REDIS_URL", "redis://localhost:6399")


@pytest.fixture(autouse=True)
def _ignore_local_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Importing crewai loads .env into the process; tests must not depend on it."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)


@pytest.fixture
def settings(worker_id: str) -> Settings:
    # One database per xdist process, so parallel tests cannot see each other's keys.
    db = 0 if worker_id == "master" else int(worker_id.removeprefix("gw")) + 1
    return Settings(
        _env_file=None,
        redis_url=f"{BASE_URL}/{db}",
        jwt_dev_secret=SECRET,
        research_backend="stub",
        stub_delay_seconds=0,
    )


@pytest.fixture
async def store(settings: Settings) -> AsyncIterator[Store]:
    store = Store(connect(settings), settings)
    await store.redis.flushdb()
    yield store
    await store.redis.aclose(close_connection_pool=True)


@pytest.fixture
async def client(settings: Settings, store: Store) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(create_app(settings, store), raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        client.headers["Authorization"] = f"Bearer {token()}"
        yield client


def token(sub: str = "user-1", expires_in: int = 60, secret: str = SECRET) -> str:
    return jwt.encode({"sub": sub, "exp": time.time() + expires_in}, secret, "HS256")


def body(**changes: object) -> dict[str, object]:
    return {
        "location": "Indiranagar, Bangalore",
        "budget_min": 20000,
        "budget_max": 30000,
        "currency": "INR",
        "preferences": ["2-BHK", "pet-friendly"],
        **changes,
    }


def query(**changes: object) -> SearchRequest:
    return SearchRequest.model_validate(body(**changes))

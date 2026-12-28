import httpx
import pytest
from conftest import body, query, token
from pydantic import SecretStr

from rental_assistant.api import create_app
from rental_assistant.settings import Settings
from rental_assistant.store import Store
from rental_assistant.worker import create_worker, stub_report


async def test_submit_poll_then_cached(client: httpx.AsyncClient, store: Store) -> None:
    first = await client.post("/v1/searches", json=body())
    assert first.status_code == 202
    assert first.json()["status"] == "queued"
    assert first.headers["retry-after"] == "5"

    await create_worker(store.settings, burst=True, handle_signals=False).async_run()

    done = await client.get(first.headers["location"])
    assert done.json()["status"] == "succeeded"
    assert len(done.json()["result"]["listings"]) == 15
    assert done.headers["content-encoding"] == "gzip"

    unchanged = await client.get(
        first.headers["location"], headers={"If-None-Match": done.headers["etag"]}
    )
    assert unchanged.status_code == 304

    # Another user, same question written differently: instant answer, no new job.
    repeat = await client.post(
        "/v1/searches",
        json=body(location=" indiranagar  bangalore", preferences=["Pet friendly", "2 bhk"]),
        headers={"Authorization": f"Bearer {token('user-2')}"},
    )
    assert repeat.status_code == 200
    assert repeat.json()["id"] == first.json()["id"]
    assert await store.queue_depth() == 0


@pytest.mark.parametrize(
    "header",
    [
        None,
        "Bearer nonsense",
        f"Bearer {token(expires_in=-120)}",
        f"Bearer {token(secret='x' * 40)}",
    ],
)
async def test_rejects_bad_tokens(client: httpx.AsyncClient, header: str | None) -> None:
    del client.headers["Authorization"]
    response = await client.post(
        "/v1/searches", json=body(), headers={"Authorization": header} if header else {}
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


@pytest.mark.parametrize(
    "changes",
    [
        {"budget_min": 5, "budget_max": 1},
        {"currency": "rupees"},
        {"location": "a\x00bc"},
        {"preferences": ["x"] * 16},
        {"unknown": 1},
    ],
)
async def test_rejects_bad_input(client: httpx.AsyncClient, changes: dict[str, object]) -> None:
    response = await client.post("/v1/searches", json=body(**changes))
    assert response.status_code == 422
    assert response.json()["error"]["fields"]


async def test_unknown_search(client: httpx.AsyncClient) -> None:
    assert (await client.get(f"/v1/searches/{'0' * 32}")).status_code == 404


async def test_per_minute_limit(client: httpx.AsyncClient, store: Store) -> None:
    store.settings.searches_per_minute = 2
    codes = [(await client.post("/v1/searches", json=body())).status_code for _ in range(3)]
    assert codes == [202, 202, 429]


async def test_daily_limit_ignores_repeats(client: httpx.AsyncClient, store: Store) -> None:
    store.settings.fresh_searches_per_day = 1
    assert (await client.post("/v1/searches", json=body())).status_code == 202
    assert (await client.post("/v1/searches", json=body())).status_code == 202
    limited = await client.post("/v1/searches", json=body(location="Pune"))
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "daily_search_limit"
    assert int(limited.headers["retry-after"]) > 0


async def test_full_queue_sheds_new_work_but_serves_cache(
    client: httpx.AsyncClient, store: Store
) -> None:
    search, _ = await store.submit(query(), "someone")
    await store.succeed(search, stub_report(query()))
    store.settings.max_queue_depth = 0
    assert (await client.post("/v1/searches", json=body())).status_code == 200
    busy = await client.post("/v1/searches", json=body(location="Pune"))
    assert busy.status_code == 503
    assert busy.headers["retry-after"] == "30"


async def test_redis_outage_is_a_clean_503(settings: Settings) -> None:
    settings.redis_url = SecretStr("redis://127.0.0.1:1/0")
    transport = httpx.ASGITransport(create_app(settings), raise_app_exceptions=False)
    headers = {"Authorization": f"Bearer {token()}"}
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/v1/searches", json=body(), headers=headers)
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "unavailable"
        assert (await client.get("/readyz")).status_code == 503
        assert (await client.get("/livez")).status_code == 200


async def test_metrics_and_queue_depth(client: httpx.AsyncClient) -> None:
    await client.post("/v1/searches", json=body())
    assert (await client.get("/internal/queue")).json() == {"depth": 1}
    assert "search_queue_depth 1.0" in (await client.get("/metrics")).text


@pytest.mark.parametrize(
    ("origin", "allowed"),
    [
        ("http://localhost:8081", True),
        ("http://192.168.1.5:8081", True),
        ("http://192.168.1.5.evil.example:8081", False),
        ("https://evil.example", False),
    ],
)
async def test_only_the_local_preview_may_call_from_a_browser(
    client: httpx.AsyncClient, origin: str, allowed: bool
) -> None:
    response = await client.get("/livez", headers={"Origin": origin})
    assert ("access-control-allow-origin" in response.headers) is allowed

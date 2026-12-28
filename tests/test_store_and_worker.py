import asyncio
import time

import pytest
from conftest import query

from rental_assistant import worker
from rental_assistant.schemas import Listing, SearchStatus
from rental_assistant.settings import Settings
from rental_assistant.store import Store
from rental_assistant.worker import create_worker, stub_report


async def run_worker(settings: Settings) -> None:
    await create_worker(settings, burst=True, handle_signals=False, poll_delay=0.05).async_run()


async def test_simultaneous_identical_questions_share_one_job(store: Store) -> None:
    results = await asyncio.gather(*(store.submit(query(), f"u{i}") for i in range(200)))
    assert len({search.id for search, _ in results}) == 1
    assert sum(not reused for _, reused in results) == 1
    assert await store.queue_depth() == 1


async def test_different_questions_do_not_share(store: Store) -> None:
    one, _ = await store.submit(query(), "u")
    two, reused = await store.submit(query(budget_max=31000), "u")
    assert one.id != two.id and not reused


async def test_failure_is_reported_and_not_cached(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def explode(*_: object) -> None:
        raise RuntimeError("provider secret detail")

    monkeypatch.setattr(worker, "research", explode)
    store.settings.job_max_tries = 1
    first, _ = await store.submit(query(), "u")
    await run_worker(store.settings)

    failed = await store.get(first.id)
    assert failed and failed.status is SearchStatus.FAILED
    assert failed.error == "research_failed"
    _, reused = await store.submit(query(), "u")
    assert not reused


async def test_transient_failure_is_retried(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = 0

    async def flaky(*_: object) -> object:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("blip")
        return stub_report(query())

    monkeypatch.setattr(worker, "research", flaky)
    search, _ = await store.submit(query(), "u")
    await run_worker(store.settings)
    done = await store.get(search.id)
    assert calls == 2 and done and done.status is SearchStatus.SUCCEEDED


async def test_timeout_fails_the_search(store: Store) -> None:
    store.settings.job_max_tries = 1
    store.settings.job_timeout_seconds = 1
    store.settings.stub_delay_seconds = 30
    search, _ = await store.submit(query(), "u")
    await run_worker(store.settings)
    done = await store.get(search.id)
    assert done and done.error == "timed_out"


async def test_abandoned_search_expires_and_can_be_retried(store: Store) -> None:
    search, _ = await store.submit(query(), "u")
    await store.mark_running(search)
    search.updated_at = time.time() - store.settings.running_stale_seconds - 1
    await store._save(search)
    seen = await store.get(search.id)
    assert seen and seen.error == "timed_out"
    replacement, reused = await store.submit(query(), "u")
    assert not reused and replacement.id != search.id


async def test_cache_expiry_is_set(store: Store) -> None:
    search, _ = await store.submit(query(), "u")
    await store.succeed(search, stub_report(query()))
    ttl = await store.redis.ttl(f"query:{query().cache_key()}")
    assert 0 < ttl <= store.settings.cache_ttl_seconds
    assert await store.redis.ttl(f"search:{search.id}") > ttl


def test_only_web_links_reach_the_app() -> None:
    data = stub_report(query()).listings[0].model_dump()
    assert Listing(**data | {"source_url": "javascript:alert(1)"}).source_url is None
    assert Listing(**data | {"source_url": "https://a.example/1"}).source_url


@pytest.mark.parametrize(
    "changes",
    [{}, {"jwt_dev_secret": "x"}, {"research_backend": "stub"}],
)
def test_production_refuses_unsafe_settings(changes: dict[str, str]) -> None:
    oidc = {"jwt_jwks_url": "https://i/jwks", "jwt_issuer": "i", "jwt_audience": "a"}
    with pytest.raises(ValueError, match=r"production|JWT_DEV_SECRET"):
        Settings(_env_file=None, environment="production", **(oidc | changes if changes else {}))
    Settings(_env_file=None, environment="production", **oidc)

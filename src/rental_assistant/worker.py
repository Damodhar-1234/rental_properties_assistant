"""Queue worker: takes searches from Redis and runs the agents.

Start with `python -m rental_assistant.worker`.
"""

import asyncio
import logging
import time
from typing import Any

from arq import Retry
from arq.worker import Worker, func
from prometheus_client import start_http_server

from .observability import JOB_DURATION, JOBS, configure_logging
from .schemas import Listing, Report, SearchRequest
from .settings import Settings, get_settings
from .store import JOB_NAME, Store, connect, deserialize_job, serialize_job

logger = logging.getLogger(__name__)


async def research(query: SearchRequest, settings: Settings) -> Report:
    if settings.research_backend == "stub":
        await asyncio.sleep(settings.stub_delay_seconds)
        return stub_report(query)
    from .crew import run_crew  # heavy import, and absent from the API image

    return await run_crew(query, settings)


def stub_report(query: SearchRequest) -> Report:
    """Varied but obviously fake listings, for load tests and working on the app."""
    homes = ["Garden-view flat", "Top-floor flat", "Quiet corner flat", "Bright studio", "Terrace"]
    extras = ["Lift", "Power backup", "Balcony", "Covered parking", "Gym"]
    count = 15
    listings = []
    for i in range(count):
        recommended = i in {2, 5, 9}
        listings.append(
            Listing(
                title=f"Sample {i + 1}: {homes[i % len(homes)]}",
                address=query.location,
                monthly_rent=round(
                    query.budget_min + (query.budget_max - query.budget_min) * i / (count - 1), -2
                ),
                bedrooms=1 + i % 3,
                bathrooms=1 + i % 2,
                area_sqft=550 + i * 45,
                amenities=[extras[i % 5], extras[(i + 2) % 5]],
                pet_policy="Allowed" if i % 2 else None,
                source_url="https://example.com/listing",
                pros=["Ten-minute walk to the metro", "Recently repainted"],
                cons=["Street parking only"] if i % 2 else ["No lift"],
                score=(94 - i) if recommended else 78 - (i * 7) % 40,
                recommended=recommended,
                recommendation_reason="Closest to what you asked for." if recommended else None,
            )
        )
    return Report(summary="Sample data for testing. These homes are not real.", listings=listings)


async def run_search(ctx: dict[str, Any], search_id: str) -> None:
    store: Store = ctx["store"]
    settings = store.settings
    search = await store.get(search_id)
    if search is None or search.finished:
        return
    await store.mark_running(search)
    started = time.monotonic()
    log = {"search_id": search_id, "attempt": ctx["job_try"]}
    try:
        async with asyncio.timeout(settings.job_timeout_seconds):
            report = await research(search.query, settings)
    except Exception as exc:  # shutdown raises CancelledError, which arq re-queues
        logger.exception("search attempt failed", extra={"fields": log})
        if ctx["job_try"] < settings.job_max_tries:
            JOBS.labels("retried").inc()
            raise Retry(defer=5 * ctx["job_try"]) from exc
        JOBS.labels("failed").inc()
        await store.fail(
            search, "timed_out" if isinstance(exc, TimeoutError) else "research_failed"
        )
        return
    await store.succeed(search, report)
    elapsed = time.monotonic() - started
    JOBS.labels("succeeded").inc()
    JOB_DURATION.observe(elapsed)
    logger.info("search finished", extra={"fields": {**log, "seconds": round(elapsed, 1)}})


def create_worker(settings: Settings, **overrides: Any) -> Worker:
    redis = connect(settings)
    options: dict[str, Any] = {
        "functions": [func(run_search, name=JOB_NAME)],
        "redis_pool": redis,
        "ctx": {"store": Store(redis, settings)},
        "max_jobs": settings.worker_concurrency,
        "max_tries": settings.job_max_tries,
        # run_search enforces the real timeout; arq's is only a backstop.
        "job_timeout": settings.job_timeout_seconds + 30,
        # On SIGTERM, stop taking jobs and let running ones finish.
        "job_completion_wait": settings.job_timeout_seconds,
        "keep_result": 0,
        "health_check_interval": 15,
        "job_serializer": serialize_job,
        "job_deserializer": deserialize_job,
    }
    return Worker(**{**options, **overrides})


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.research_backend == "crew":
        from . import crew  # noqa: F401  fail at start-up, not on the first job
    start_http_server(9000)
    asyncio.set_event_loop(asyncio.new_event_loop())
    create_worker(settings).run()


if __name__ == "__main__":
    main()

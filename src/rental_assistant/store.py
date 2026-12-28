"""Redis: answer cache, in-flight de-duplication, job queue and rate limits.

    query:{hash}  -> search id   one entry per distinct question
    search:{id}   -> Search JSON

While a search runs, `query:` makes identical questions share it. Once it succeeds the
same entry is the cache, living for CACHE_TTL_SECONDS. Failures drop it, so a retry
starts fresh.
"""

import hashlib
import json
import time
import uuid
from collections.abc import Awaitable
from typing import Any, cast

from arq.connections import ArqRedis
from arq.constants import default_queue_name
from redis.asyncio import BlockingConnectionPool

from .schemas import Report, Search, SearchRequest, SearchStatus
from .settings import Settings

JOB_NAME = "run_search"

# Set KEYS[1] only if it still holds the value we last saw ('' = absent).
_CLAIM = """
if (redis.call('GET', KEYS[1]) or '') == ARGV[1] then
  redis.call('SET', KEYS[1], ARGV[2], 'EX', ARGV[3])
  return 1
end
return 0
"""
# Delete / extend KEYS[1] only if this search still owns it.
_RELEASE = "if redis.call('GET', KEYS[1]) == ARGV[1] then redis.call('DEL', KEYS[1]) end return 1"
_EXTEND = """
if redis.call('GET', KEYS[1]) == ARGV[1] then redis.call('EXPIRE', KEYS[1], ARGV[2]) end
return 1
"""


class QueueFull(Exception):
    pass


class LimitExceeded(Exception):
    def __init__(self, code: str, retry_after: int) -> None:
        super().__init__(code)
        self.code = code
        self.retry_after = retry_after


# arq defaults to pickle, which would let anyone who can write to Redis run code here.
def serialize_job(data: dict[str, Any]) -> bytes:
    return json.dumps(data, default=str).encode()


def deserialize_job(data: bytes) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(data)
    return loaded


def connect(settings: Settings) -> ArqRedis:
    pool = BlockingConnectionPool.from_url(
        settings.redis_url.get_secret_value(),
        max_connections=settings.redis_max_connections,
        timeout=5,  # wait for a free connection under load rather than failing at once
        socket_connect_timeout=5,
        socket_timeout=10,
        health_check_interval=30,
    )
    return ArqRedis(
        connection_pool=pool, job_serializer=serialize_job, job_deserializer=deserialize_job
    )


class Store:
    def __init__(self, redis: ArqRedis, settings: Settings) -> None:
        self.redis = redis
        self.settings = settings

    async def submit(self, query: SearchRequest, user_id: str) -> tuple[Search, bool]:
        """Return (search, reused). `reused` means no new agent run was started."""
        key = f"query:{query.cache_key()}"
        current = await self.redis.get(key)
        if current and (existing := await self.get(current.decode())):
            if existing.status is not SearchStatus.FAILED:
                return existing, True

        if await self.queue_depth() >= self.settings.max_queue_depth:
            raise QueueFull
        await self._limit(
            user_id, "daily_search_limit", self.settings.fresh_searches_per_day, 86400
        )

        now = time.time()
        search = Search(
            id=uuid.uuid4().hex,
            status=SearchStatus.QUEUED,
            query=query,
            created_at=now,
            updated_at=now,
        )
        await self._save(search)
        in_flight_ttl = self.settings.queue_timeout_seconds + self.settings.running_stale_seconds
        claimed = await self._eval(
            _CLAIM, key, current.decode() if current else "", search.id, str(in_flight_ttl)
        )
        if not claimed:
            # Someone asked the same thing a moment earlier; share their search.
            await self.redis.delete(f"search:{search.id}")
            winner = await self.redis.get(key)
            if winner and (existing := await self.get(winner.decode())):
                return existing, True
            raise QueueFull

        try:
            await self.redis.enqueue_job(
                JOB_NAME,
                search.id,
                _job_id=search.id,
                _expires=self.settings.queue_timeout_seconds,
            )
        except BaseException:
            await self._eval(_RELEASE, key, search.id)
            raise
        return search, False

    async def get(self, search_id: str) -> Search | None:
        raw = await self.redis.get(f"search:{search_id}")
        if raw is None:
            return None
        search = Search.model_validate_json(raw)
        # A search whose worker vanished for good would otherwise look active for ever.
        age = time.time() - search.updated_at
        if (search.status is SearchStatus.QUEUED and age > self.settings.queue_timeout_seconds) or (
            search.status is SearchStatus.RUNNING and age > self.settings.running_stale_seconds
        ):
            search.status, search.error = SearchStatus.FAILED, "timed_out"
        return search

    async def mark_running(self, search: Search) -> None:
        search.status, search.updated_at = SearchStatus.RUNNING, time.time()
        await self._save(search)

    async def succeed(self, search: Search, report: Report) -> None:
        search.status, search.result = SearchStatus.SUCCEEDED, report
        search.updated_at = time.time()
        await self._save(search)
        await self._eval(
            _EXTEND,
            f"query:{search.query.cache_key()}",
            search.id,
            str(self.settings.cache_ttl_seconds),
        )

    async def fail(self, search: Search, error: str) -> None:
        search.status, search.error = SearchStatus.FAILED, error
        search.updated_at = time.time()
        await self._save(search)
        await self._eval(_RELEASE, f"query:{search.query.cache_key()}", search.id)

    async def limit_requests(self, user_id: str) -> None:
        await self._limit(user_id, "rate_limited", self.settings.searches_per_minute, 60)

    async def queue_depth(self) -> int:
        """Waiting plus running searches: arq removes a job only when it finishes."""
        return int(await self.redis.zcard(default_queue_name))

    async def _eval(self, script: str, key: str, *args: str) -> int:
        # redis-py types this as sync-or-async; the asyncio client always returns an awaitable.
        return await cast(Awaitable[int], self.redis.eval(script, 1, key, *args))

    async def _save(self, search: Search) -> None:
        await self.redis.set(
            f"search:{search.id}", search.model_dump_json(), ex=self.settings.record_ttl_seconds
        )

    async def _limit(self, user_id: str, code: str, limit: int, window: int) -> None:
        now = int(time.time())
        user = hashlib.sha256(user_id.encode()).hexdigest()[:32]
        key = f"limit:{code}:{user}:{now // window}"
        async with self.redis.pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, window)
            count, _ = await pipe.execute()
        if count > limit:
            raise LimitExceeded(code, window - now % window)

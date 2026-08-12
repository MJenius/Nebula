import hashlib
import logging
from typing import Any

import orjson
import redis.asyncio as aioredis


logger = logging.getLogger(__name__)
RATE_LIMIT_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
local ttl = redis.call('TTL', KEYS[1])
return {count, ttl}
"""


class CacheRepository:
    """Redis-backed semantic cache and rate-limit counter repository."""

    def __init__(self, pool: aioredis.ConnectionPool):
        self._pool = pool
        self._redis = aioredis.Redis(connection_pool=pool)

    @classmethod
    def from_url(cls, redis_url: str) -> "CacheRepository":
        pool = aioredis.ConnectionPool.from_url(
            redis_url,
            max_connections=20,
            decode_responses=True,
        )
        return cls(pool)

    @staticmethod
    def normalize_query(query: str) -> str:
        return query.strip()

    @staticmethod
    def cache_key(namespace: str, version: str, payload: dict[str, Any]) -> str:
        canonical = orjson.dumps(payload, option=orjson.OPT_SORT_KEYS)
        digest = hashlib.sha256(canonical).hexdigest()
        return f"nebula:{namespace}:{version}:{digest}"

    @staticmethod
    def rate_limit_key(identity: str) -> str:
        digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()
        return f"nebula:rate-limit:v1:{digest}"

    async def get_json(self, key: str) -> dict | None:
        try:
            raw = await self._redis.get(key)
        except Exception as exc:
            logger.warning("Cache read failed for %s; treating as miss: %s", key, exc)
            return None

        if raw is None:
            logger.info("Cache miss: %s", key)
            return None

        try:
            data = orjson.loads(raw)
        except Exception as exc:
            logger.warning(
                "Malformed cache entry for %s; treating as miss: %s", key, exc
            )
            return None

        if not isinstance(data, dict):
            logger.warning("Malformed cache entry for %s; expected an object", key)
            return None

        logger.info("Cache hit: %s", key)
        return data

    async def set_json(self, key: str, data: dict, ttl: int) -> None:
        try:
            await self._redis.set(key, orjson.dumps(data), ex=ttl)
        except Exception as exc:
            logger.warning("Cache write failed for %s; skipping write: %s", key, exc)

    async def increment_rate_limit(
        self, key: str, window: int
    ) -> tuple[int, int] | None:
        try:
            count, ttl = await self._redis.eval(RATE_LIMIT_SCRIPT, 1, key, window)
            return int(count), max(int(ttl), 1)
        except Exception as exc:
            logger.warning("Redis rate-limit failure; failing open: %s", exc)
            return None

    async def close(self) -> None:
        await self._pool.disconnect()

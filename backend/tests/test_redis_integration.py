import asyncio
import os

import pytest

from backend.repositories.cache import CacheRepository


pytestmark = pytest.mark.redis


@pytest.fixture
async def redis_repository():
    url = os.getenv("NEBULA_TEST_REDIS_URL")
    if not url:
        pytest.skip("NEBULA_TEST_REDIS_URL is not configured")
    if url == os.getenv("REDIS_URL"):
        pytest.fail("Test and application Redis URLs must differ")

    repository = CacheRepository.from_url(url)
    await repository._redis.flushdb()
    yield repository
    await repository._redis.flushdb()
    await repository.close()


@pytest.mark.asyncio
async def test_real_redis_cache_round_trip_and_expiry(redis_repository):
    await redis_repository.set_json("test:cache", {"ok": True}, ttl=30)
    assert await redis_repository.get_json("test:cache") == {"ok": True}
    ttl = await redis_repository._redis.ttl("test:cache")
    assert 0 < ttl <= 30


@pytest.mark.asyncio
async def test_real_redis_fixed_window_is_atomic_under_concurrency(redis_repository):
    key = CacheRepository.rate_limit_key("semantic", "concurrent-client")
    states = []
    for _ in range(10):
        states.extend(
            await asyncio.gather(
                *(redis_repository.increment_rate_limit(key, 60) for _ in range(10))
            )
        )
    counts = sorted(state[0] for state in states)
    assert counts == list(range(1, 101))
    assert all(0 < state[1] <= 60 for state in states)

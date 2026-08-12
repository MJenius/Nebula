from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from backend.dependencies import get_search_service, rate_limiter
from backend.repositories.cache import CacheRepository


def request_for(client_ip="127.0.0.1", *, requests=2, window=60):
    return SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(
                settings=SimpleNamespace(
                    rate_limit_window=window,
                    rate_limit_requests=requests,
                )
            )
        ),
        client=SimpleNamespace(host=client_ip),
    )


class FakeWindowCache:
    def __init__(self):
        self.counts = {}

    async def increment_rate_limit(self, key, window):
        count = self.counts.get(key, 0) + 1
        self.counts[key] = count
        return count, window

    def expire(self):
        self.counts.clear()


def test_missing_search_service_returns_503():
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(search_service=None))
    )

    with pytest.raises(HTTPException) as error:
        get_search_service(request)

    assert error.value.status_code == 503
    assert error.value.detail == "Search service is unavailable"


@pytest.mark.asyncio
async def test_rate_limiter_allows_requests_when_redis_is_unavailable():
    await rate_limiter(request_for(), cache=None)


@pytest.mark.asyncio
async def test_rate_limiter_allows_below_and_at_boundary_then_rejects():
    cache = FakeWindowCache()
    request = request_for(requests=2, window=45)

    await rate_limiter(request, cache=cache)
    await rate_limiter(request, cache=cache)
    with pytest.raises(HTTPException) as error:
        await rate_limiter(request, cache=cache)

    assert error.value.status_code == 429
    assert error.value.detail == "Rate limit exceeded"
    assert error.value.headers == {"Retry-After": "45"}


@pytest.mark.asyncio
async def test_rate_limiter_keeps_clients_independent_and_resets_after_window():
    cache = FakeWindowCache()
    first = request_for("192.0.2.1", requests=1)
    second = request_for("192.0.2.2", requests=1)

    await rate_limiter(first, cache=cache)
    await rate_limiter(second, cache=cache)
    with pytest.raises(HTTPException):
        await rate_limiter(first, cache=cache)

    assert len(cache.counts) == 2
    assert CacheRepository.rate_limit_key("192.0.2.1") in cache.counts

    cache.expire()
    await rate_limiter(first, cache=cache)

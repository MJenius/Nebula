from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from backend.dependencies import (
    client_ip,
    enforce_rate_limit,
    get_search_service,
    semantic_rate_limiter,
)
from backend.repositories.cache import CacheRepository


def request_for(
    client="127.0.0.1", *, limit=2, window=60, headers=None, path="/engine/search"
):
    return SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(
                search_service=None,
                settings=SimpleNamespace(
                    semantic_rate_limit=limit,
                    semantic_rate_limit_window=window,
                ),
            )
        ),
        client=SimpleNamespace(host=client),
        headers=headers or {},
        url=SimpleNamespace(path=path),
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


class FailingCache:
    async def increment_rate_limit(self, key, window):
        return None


def test_missing_search_service_returns_503():
    with pytest.raises(HTTPException) as error:
        get_search_service(request_for())
    assert error.value.status_code == 503


def test_client_identity_uses_socket_peer_not_forwarded_headers():
    request = request_for(
        "192.0.2.1",
        headers={"x-forwarded-for": "203.0.113.9"},
    )
    assert client_ip(request) == "192.0.2.1"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "scope",
    ["auth-login-ip", "auth-register-ip", "auth-refresh-ip", "semantic"],
)
async def test_policy_boundaries_return_stable_429_and_retry_after(scope):
    cache = FakeWindowCache()
    request = request_for(window=45)
    for _ in range(2):
        await enforce_rate_limit(
            request,
            cache,
            scope=scope,
            identity="client",
            limit=2,
            window=45,
        )

    with pytest.raises(HTTPException) as error:
        await enforce_rate_limit(
            request,
            cache,
            scope=scope,
            identity="client",
            limit=2,
            window=45,
        )

    assert error.value.status_code == 429
    assert error.value.detail == "Rate limit exceeded"
    assert error.value.headers == {"Retry-After": "45"}


@pytest.mark.asyncio
async def test_rate_limits_isolate_scope_identity_and_reset():
    cache = FakeWindowCache()
    request = request_for()
    combinations = [
        ("auth-login-ip", "first"),
        ("auth-login-ip", "second"),
        ("auth-register-ip", "first"),
        ("social-mutation", "user-a:ip"),
        ("social-mutation", "user-b:ip"),
    ]
    for scope, identity in combinations:
        await enforce_rate_limit(
            request, cache, scope=scope, identity=identity, limit=1, window=60
        )

    assert len(cache.counts) == len(combinations)
    assert CacheRepository.rate_limit_key("auth-login-ip", "first") in cache.counts
    cache.expire()
    await enforce_rate_limit(
        request,
        cache,
        scope="auth-login-ip",
        identity="first",
        limit=1,
        window=60,
    )


@pytest.mark.asyncio
async def test_redis_rate_limit_failure_is_explicitly_fail_open():
    request = request_for(limit=1)
    await enforce_rate_limit(
        request,
        None,
        scope="auth-login-ip",
        identity="client",
        limit=1,
        window=60,
    )
    await enforce_rate_limit(
        request,
        FailingCache(),
        scope="auth-login-ip",
        identity="client",
        limit=1,
        window=60,
    )


@pytest.mark.asyncio
async def test_semantic_dependency_uses_configured_policy_and_client_ip():
    cache = FakeWindowCache()
    request = request_for("192.0.2.7", limit=1, window=30)
    await semantic_rate_limiter(request, cache)
    with pytest.raises(HTTPException):
        await semantic_rate_limiter(request, cache)
    assert (
        CacheRepository.rate_limit_key("semantic-engine", "192.0.2.7") in cache.counts
    )


@pytest.mark.asyncio
async def test_browse_rate_limit_is_isolated_from_engine_search():
    cache = FakeWindowCache()
    await semantic_rate_limiter(request_for(path="/api/search"), cache)
    await semantic_rate_limiter(request_for(path="/engine/search"), cache)

    assert len(cache.counts) == 2

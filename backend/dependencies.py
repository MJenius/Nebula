import logging
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from backend.repositories.cache import CacheRepository
from backend.services.search import SearchService


logger = logging.getLogger(__name__)


def get_search_service(request: Request) -> SearchService:
    service = request.app.state.search_service
    if service is None:
        raise HTTPException(status_code=503, detail="Search service is unavailable")
    return service


def get_cache_repository(request: Request) -> CacheRepository | None:
    return request.app.state.cache_repository


async def rate_limiter(
    request: Request,
    cache: Annotated[CacheRepository | None, Depends(get_cache_repository)],
) -> None:
    if cache is None:
        return

    settings = request.app.state.settings
    client_ip = request.client.host if request.client else "unknown"
    key = CacheRepository.rate_limit_key(client_ip)
    state = await cache.increment_rate_limit(key, settings.rate_limit_window)
    if state is None:
        return

    count, retry_after = state
    if count > settings.rate_limit_requests:
        logger.warning("Rate limit rejected client=%s", client_ip)
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded",
            headers={"Retry-After": str(retry_after)},
        )

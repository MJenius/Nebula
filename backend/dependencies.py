import logging
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db_session
from backend.repositories.cache import CacheRepository
from backend.schemas.auth import AuthenticatedUser
from backend.services.auth import AuthService, InvalidCredentials
from backend.services.search import SearchService


bearer_scheme = HTTPBearer(auto_error=False)
logger = logging.getLogger(__name__)


def get_search_service(request: Request) -> SearchService:
    service = request.app.state.search_service
    if service is None:
        raise HTTPException(status_code=503, detail="Search service is unavailable")
    return service


def get_cache_repository(request: Request) -> CacheRepository | None:
    return request.app.state.cache_repository


def get_auth_service(request: Request) -> AuthService:
    service = request.app.state.auth_service
    if service is None:
        raise HTTPException(
            status_code=503,
            detail="Authentication service is unavailable",
        )
    return service


async def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> AuthenticatedUser:
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        user = await service.authenticate_access(session, credentials.credentials)
    except InvalidCredentials:
        raise HTTPException(
            status_code=401,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    return AuthenticatedUser.model_validate(user)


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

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


def client_ip(request: Request) -> str:
    """Use the socket peer only; proxy headers are untrusted by default."""
    return request.client.host if request.client else "unknown"


async def enforce_rate_limit(
    request: Request,
    cache: CacheRepository | None,
    *,
    scope: str,
    identity: str,
    limit: int,
    window: int,
) -> None:
    if cache is None:
        return

    key = CacheRepository.rate_limit_key(scope, identity)
    state = await cache.increment_rate_limit(key, window)
    if state is None:
        logger.warning("Rate limiter unavailable; failing open scope=%s", scope)
        return

    count, retry_after = state
    if count > limit:
        metrics = getattr(request.app.state, "metrics", None)
        if metrics:
            metrics.rate_limit_rejected()
        logger.warning("Rate limit rejected scope=%s", scope)
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded",
            headers={"Retry-After": str(retry_after)},
        )


async def semantic_rate_limiter(
    request: Request,
    cache: Annotated[CacheRepository | None, Depends(get_cache_repository)],
) -> None:
    settings = request.app.state.settings
    scope = (
        "semantic-browse" if request.url.path == "/api/search" else "semantic-engine"
    )
    await enforce_rate_limit(
        request,
        cache,
        scope=scope,
        identity=client_ip(request),
        limit=settings.semantic_rate_limit,
        window=settings.semantic_rate_limit_window,
    )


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

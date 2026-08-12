from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from backend.dependencies import get_search_service, rate_limiter
from backend.schemas.search import EngineSearchRequest
from backend.services.search import MovieNotFoundError, SearchService


router = APIRouter(prefix="/engine")


def _server_error(exc: Exception) -> HTTPException:
    return HTTPException(status_code=500, detail=str(exc))


@router.post("/search")
async def engine_search(
    request: EngineSearchRequest,
    service: Annotated[SearchService, Depends(get_search_service)],
    _: Annotated[None, Depends(rate_limiter)],
) -> dict:
    try:
        return await service.engine_search(request.query)
    except Exception as exc:
        raise _server_error(exc) from exc


@router.get("/similar/{movie_id}")
async def engine_similar(
    movie_id: str,
    service: Annotated[SearchService, Depends(get_search_service)],
    _: Annotated[None, Depends(rate_limiter)],
) -> dict:
    try:
        return await service.similar_movies(movie_id)
    except MovieNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Movie not found") from exc
    except Exception as exc:
        raise _server_error(exc) from exc

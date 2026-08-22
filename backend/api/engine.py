import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from backend.dependencies import get_search_service, semantic_rate_limiter
from backend.schemas.search import EngineSearchRequest
from backend.services.search import MovieNotFoundError, SearchService


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/engine")


def _server_error(exc: Exception) -> HTTPException:
    logger.exception("Semantic operation failed error_type=%s", type(exc).__name__)
    return HTTPException(status_code=503, detail="Semantic search is unavailable")


@router.post("/search")
async def engine_search(
    request: EngineSearchRequest,
    service: Annotated[SearchService, Depends(get_search_service)],
    _: Annotated[None, Depends(semantic_rate_limiter)],
) -> dict:
    try:
        return await service.engine_search(request.query)
    except Exception as exc:
        raise _server_error(exc) from exc


@router.get("/similar/{movie_id}")
async def engine_similar(
    movie_id: str,
    service: Annotated[SearchService, Depends(get_search_service)],
    _: Annotated[None, Depends(semantic_rate_limiter)],
) -> dict:
    try:
        return await service.similar_movies(movie_id)
    except MovieNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Movie not found") from exc
    except Exception as exc:
        raise _server_error(exc) from exc

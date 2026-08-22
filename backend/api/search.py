import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.dependencies import get_search_service, semantic_rate_limiter
from backend.schemas.search import SearchRequest
from backend.services.search import SearchService


logger = logging.getLogger(__name__)
router = APIRouter()


def _server_error(exc: Exception) -> HTTPException:
    logger.exception("Semantic operation failed error_type=%s", type(exc).__name__)
    return HTTPException(status_code=503, detail="Semantic search is unavailable")


@router.get("/api/search")
async def api_search(
    service: Annotated[SearchService, Depends(get_search_service)],
    _: Annotated[None, Depends(semantic_rate_limiter)],
    q: str = Query("", description="Search query text"),
    genre: str | None = Query(None, description="Filter by genre name"),
    decade: str | None = Query(
        None,
        description="Filter by decade (e.g., '2020s')",
    ),
    rating: float | None = Query(None, description="Minimum rating filter"),
    min_year: int | None = Query(None, description="Minimum release year"),
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    limit: int = Query(20, ge=1, le=100, description="Results per page"),
) -> dict:
    try:
        return await service.browse(
            query=q,
            genre=genre,
            decade=decade,
            rating=rating,
            min_year=min_year,
            page=page,
            limit=limit,
        )
    except Exception as exc:
        raise _server_error(exc) from exc


@router.post("/search")
async def search_movies(
    request: SearchRequest,
    service: Annotated[SearchService, Depends(get_search_service)],
    _: Annotated[None, Depends(semantic_rate_limiter)],
) -> dict:
    try:
        return await service.legacy_graph_search(request.query, request.top_k)
    except Exception as exc:
        raise _server_error(exc) from exc


async def _movie_catalog(service: SearchService) -> dict:
    try:
        return await service.movie_catalog()
    except Exception as exc:
        raise _server_error(exc) from exc


@router.get("/movies")
async def get_movies(
    service: Annotated[SearchService, Depends(get_search_service)],
) -> dict:
    return await _movie_catalog(service)


@router.get("/graph")
async def get_graph_data(
    service: Annotated[SearchService, Depends(get_search_service)],
) -> dict:
    return await _movie_catalog(service)


@router.get("/browse")
async def browse_movies(
    service: Annotated[SearchService, Depends(get_search_service)],
) -> dict:
    return await _movie_catalog(service)

import asyncio

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, PlainTextResponse


router = APIRouter()


@router.get("/")
def home() -> dict[str, str]:
    return {"message": "Nebula API is running. Go to /docs for swagger UI."}


@router.get("/health/live", tags=["health"])
def live() -> dict[str, str]:
    return {"status": "live"}


async def _check(call, *, timeout: float = 1.0) -> bool:
    try:
        return bool(await asyncio.wait_for(call(), timeout=timeout))
    except Exception:
        return False


@router.get("/health/ready", tags=["health"])
async def ready(request: Request) -> JSONResponse:
    database = request.app.state.database
    embedding = request.app.state.embedding_service
    pinecone = request.app.state.pinecone_repository
    redis = request.app.state.cache_repository

    postgres_ok = bool(database) and await _check(database.ping)
    pinecone_ok = bool(pinecone) and await _check(pinecone.ping)
    redis_ok = bool(redis) and await _check(redis.ping)
    dependencies = {
        "postgres": "ok" if postgres_ok else "unavailable",
        "embedding_model": "ok" if embedding is not None else "unavailable",
        "pinecone": "ok" if pinecone_ok else "unavailable",
        "redis": "ok" if redis_ok else "degraded",
    }
    is_ready = postgres_ok and embedding is not None and pinecone_ok
    return JSONResponse(
        status_code=200 if is_ready else 503,
        content={
            "status": "ready" if is_ready else "not_ready",
            "dependencies": dependencies,
        },
    )


@router.get("/metrics", tags=["operations"], include_in_schema=False)
def metrics(request: Request) -> PlainTextResponse:
    return PlainTextResponse(
        request.app.state.metrics.render(),
        media_type="text/plain; version=0.0.4",
    )

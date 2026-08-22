import asyncio
import logging
import re
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.api import (
    auth_router,
    diary_router,
    engine_router,
    health_router,
    notifications_router,
    social_router,
    search_router,
    users_router,
    watchlist_router,
)
from backend.config import Settings
from backend.database import create_database
from backend.errors import (
    http_exception_handler,
    unexpected_exception_handler,
    validation_exception_handler,
)
from backend.observability import Metrics, log_event
from backend.repositories.auth import AuthRepository
from backend.repositories.cache import CacheRepository
from backend.repositories.pinecone import PineconeRepository
from backend.security import PasswordService, TokenService
from backend.services.auth import AuthService
from backend.services.embedding import EmbeddingService
from backend.services.graph import GraphService
from backend.services.search import SearchService


logger = logging.getLogger(__name__)
REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def _load_embedding(settings: Settings) -> EmbeddingService:
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(settings.embedding_model_name)
    return EmbeddingService(model)


def _load_movies(settings: Settings) -> PineconeRepository:
    from pinecone import Pinecone

    client = Pinecone(api_key=settings.pinecone_api_key)
    return PineconeRepository(
        client.Index(settings.pinecone_index_name),
        namespace=settings.catalog_version,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):  # noqa: C901
    settings: Settings = app.state.settings
    settings.validate_runtime()
    if settings.database_url and settings.refresh_cookie_samesite not in {
        "lax",
        "strict",
        "none",
    }:
        raise RuntimeError("REFRESH_COOKIE_SAMESITE must be lax, strict, or none")
    if (
        settings.database_url
        and settings.refresh_cookie_samesite == "none"
        and not settings.refresh_cookie_secure
    ):
        raise RuntimeError(
            "SameSite=None refresh cookies require REFRESH_COOKIE_SECURE=true"
        )
    cache = None
    tokens = TokenService(settings) if settings.database_url else None
    embedding = None
    database = create_database(settings)
    auth = None
    movies = None

    if not settings.testing:
        try:
            cache = CacheRepository.from_url(settings.redis_url)
        except Exception:
            logger.exception("Failed to initialize Redis repository")

        try:
            embedding = await asyncio.to_thread(_load_embedding, settings)
        except Exception:
            logger.exception("Failed to initialize embedding model")

        try:
            movies = await asyncio.to_thread(_load_movies, settings)
        except Exception:
            logger.exception("Failed to initialize Pinecone repository")

    app.state.cache_repository = cache
    app.state.embedding_service = embedding
    app.state.pinecone_repository = movies
    app.state.search_service = (
        SearchService(
            embedding,
            movies,
            GraphService(),
            cache=cache,
            embedding_dimension=settings.embedding_dimension,
            cache_schema_version=settings.cache_schema_version,
            embedding_model_version=settings.embedding_model_name,
            catalog_version=settings.catalog_version,
            index_version=settings.pinecone_index_name,
            algorithm_version=settings.search_algorithm_version,
            search_cache_ttl=settings.search_cache_ttl,
            similar_cache_ttl=settings.similar_cache_ttl,
            catalog_cache_ttl=settings.catalog_cache_ttl,
            metrics=app.state.metrics,
        )
        if embedding and movies
        else None
    )
    app.state.database = database
    if database and settings.jwt_secret:
        auth = AuthService(
            AuthRepository(),
            await asyncio.to_thread(PasswordService),
            tokens,
        )
    app.state.auth_service = auth

    try:
        yield
    finally:
        if cache:
            await cache.close()
        if database:
            await database.close()


def create_app(settings: Settings | None = None) -> FastAPI:
    app = FastAPI(
        title="Nebula API",
        description="Semantic Search Engine for Movies",
        lifespan=lifespan,
    )
    app.state.settings = settings or Settings.from_env()
    app.state.database = None
    app.state.auth_service = None
    app.state.cache_repository = None
    app.state.embedding_service = None
    app.state.pinecone_repository = None
    app.state.search_service = None
    app.state.metrics = Metrics()

    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, unexpected_exception_handler)

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        incoming = request.headers.get("X-Request-ID", "")
        request_id = (
            incoming if REQUEST_ID_PATTERN.fullmatch(incoming) else str(uuid.uuid4())
        )
        request.state.request_id = request_id
        started = time.perf_counter()
        try:
            response = await call_next(request)
            status_code = response.status_code
        except Exception:
            status_code = 500
            raise
        finally:
            duration = time.perf_counter() - started
            route = request.scope.get("route")
            path = getattr(route, "path", "unmatched")
            app.state.metrics.observe_http(request.method, path, status_code, duration)
            log_event(
                "info" if status_code < 500 else "error",
                "http_request",
                request_id=request_id,
                method=request.method,
                path=path,
                status_code=status_code,
                duration_ms=round(duration * 1000, 2),
            )
        response.headers["X-Request-ID"] = request_id
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(app.state.settings.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(users_router)
    app.include_router(watchlist_router)
    app.include_router(diary_router)
    app.include_router(search_router)
    app.include_router(social_router)
    app.include_router(notifications_router)
    app.include_router(engine_router)
    return app


app = create_app()

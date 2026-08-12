import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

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
from backend.repositories.auth import AuthRepository
from backend.repositories.cache import CacheRepository
from backend.repositories.pinecone import PineconeRepository
from backend.security import PasswordService, TokenService
from backend.services.auth import AuthService
from backend.services.embedding import EmbeddingService
from backend.services.graph import GraphService
from backend.services.search import SearchService


logger = logging.getLogger(__name__)


def _load_embedding(settings: Settings) -> EmbeddingService:
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(settings.embedding_model_name)
    return EmbeddingService(model)


def _load_movies(settings: Settings) -> PineconeRepository:
    from pinecone import Pinecone

    client = Pinecone(api_key=settings.pinecone_api_key)
    return PineconeRepository(client.Index(settings.pinecone_index_name))


@asynccontextmanager
async def lifespan(app: FastAPI):  # noqa: C901
    settings: Settings = app.state.settings
    if settings.database_url and not settings.jwt_secret:
        raise RuntimeError(
            "JWT_SECRET is required when the PostgreSQL authentication backend is enabled"
        )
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

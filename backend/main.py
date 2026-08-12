import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api import engine_router, health_router, search_router
from backend.config import Settings
from backend.repositories.cache import CacheRepository
from backend.repositories.pinecone import PineconeRepository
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
async def lifespan(app: FastAPI):
    settings: Settings = app.state.settings
    cache = None
    embedding = None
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

    try:
        yield
    finally:
        if cache:
            await cache.close()


def create_app(settings: Settings | None = None) -> FastAPI:
    app = FastAPI(
        title="Nebula API",
        description="Semantic Search Engine for Movies",
        lifespan=lifespan,
    )
    app.state.settings = settings or Settings.from_env()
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
    app.include_router(search_router)
    app.include_router(engine_router)
    return app


app = create_app()

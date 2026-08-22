import asyncio
import logging
from typing import Any

from backend.observability import Metrics, Timer
from backend.repositories.cache import CacheRepository
from backend.repositories.pinecone import PineconeRepository
from backend.services.embedding import EmbeddingService
from backend.services.graph import GraphService


logger = logging.getLogger(__name__)

DECADE_RANGES = {
    "2020s": (2020, 2029),
    "2010s": (2010, 2019),
    "2000s": (2000, 2009),
    "1990s": (1990, 1999),
    "Earlier": (1900, 1989),
}


class MovieNotFoundError(Exception):
    pass


def build_metadata_filter(
    genre: str | None,
    decade: str | None,
    rating: float | None,
    min_year: int | None = None,
) -> dict | None:
    conditions = []

    if genre:
        conditions.append({"genres": {"$eq": genre}})
    if rating is not None and rating > 0:
        conditions.append({"rating": {"$gte": rating}})
    if min_year:
        conditions.append({"year": {"$gte": min_year}})
    if decade in DECADE_RANGES:
        start_year, end_year = DECADE_RANGES[decade]
        conditions.extend(
            (
                {"year": {"$gte": start_year}},
                {"year": {"$lte": end_year}},
            )
        )

    if not conditions:
        return None
    return conditions[0] if len(conditions) == 1 else {"$and": conditions}


class SearchService:
    def __init__(
        self,
        embedding: EmbeddingService,
        movies: PineconeRepository,
        graph: GraphService,
        *,
        cache: CacheRepository | None = None,
        embedding_dimension: int = 384,
        cache_schema_version: str = "v1",
        embedding_model_version: str = "all-MiniLM-L6-v2",
        catalog_version: str = "v1",
        index_version: str = "nebula-index",
        algorithm_version: str = "v1",
        search_cache_ttl: int = 900,
        similar_cache_ttl: int = 3600,
        catalog_cache_ttl: int = 21600,
        metrics: Metrics | None = None,
    ):
        self._embedding = embedding
        self._movies = movies
        self._graph = graph
        self._cache = cache
        self._embedding_dimension = embedding_dimension
        self._cache_schema_version = cache_schema_version
        self._cache_context = {
            "embedding_model": embedding_model_version,
            "embedding_dimension": embedding_dimension,
            "catalog": catalog_version,
            "index": index_version,
            "algorithm": algorithm_version,
        }
        self._search_cache_ttl = search_cache_ttl
        self._similar_cache_ttl = similar_cache_ttl
        self._catalog_cache_ttl = catalog_cache_ttl
        self._metrics = metrics

    def _cache_key(self, namespace: str, payload: dict) -> str:
        return CacheRepository.cache_key(
            namespace,
            self._cache_schema_version,
            {**self._cache_context, **payload},
        )

    async def _measure(self, operation: str, awaitable):
        with Timer(self._metrics, operation):
            return await awaitable

    async def _embed(self, text: str) -> list[float]:
        return await self._measure("embedding", self._embedding.encode(text))

    async def _query(self, **kwargs):
        return await self._measure("pinecone", self._movies.query(**kwargs))

    async def _find_by_id(self, movie_id: str):
        return await self._measure("pinecone", self._movies.find_by_id(movie_id))

    async def _graph_call(self, function, *args):
        return await self._measure("graph", asyncio.to_thread(function, *args))

    async def _cached(self, namespace: str, payload: dict) -> tuple[str, dict | None]:
        key = self._cache_key(namespace, payload)
        cached = (
            await self._measure("cache_read", self._cache.get_json(key))
            if self._cache
            else None
        )
        if self._metrics:
            self._metrics.cache_event("hit" if cached is not None else "miss")
        return key, cached

    async def _store(self, key: str, result: dict, ttl: int) -> None:
        if self._cache:
            await self._measure("cache_write", self._cache.set_json(key, result, ttl))

    async def browse(
        self,
        *,
        query: str = "",
        genre: str | None = None,
        decade: str | None = None,
        rating: float | None = None,
        min_year: int | None = None,
        page: int = 1,
        limit: int = 20,
    ) -> dict:
        query = CacheRepository.normalize_query(query)
        key, cached = await self._cached(
            "search",
            {
                "query": query,
                "genre": genre,
                "decade": decade,
                "rating": rating,
                "min_year": min_year,
                "page": page,
                "limit": limit,
                "top_k": 200,
            },
        )
        if cached is not None:
            return cached

        vector = (
            await self._embed(query) if query else [0.1] * self._embedding_dimension
        )
        matches = await self._query(
            vector=vector,
            top_k=200,
            include_metadata=True,
            metadata_filter=build_metadata_filter(
                genre,
                decade,
                rating,
                min_year,
            ),
        )
        all_movies = [self._browse_movie(match) for match in matches]
        start = (page - 1) * limit
        end = start + limit
        logger.info(
            "Browse search returned %s matches for query=%r",
            len(all_movies),
            query,
        )
        result = {
            "movies": all_movies[start:end],
            "total": len(all_movies),
            "page": page,
            "limit": limit,
            "hasMore": end < len(all_movies),
        }
        await self._store(key, result, self._search_cache_ttl)
        return result

    async def legacy_graph_search(self, query: str, top_k: int) -> dict:
        query = CacheRepository.normalize_query(query)
        key, cached = await self._cached(
            "legacy-search",
            {
                "query": query,
                "top_k": top_k,
                "graph_threshold": self._graph.SEARCH_THRESHOLD,
            },
        )
        if cached is not None:
            return {**cached, "cached": True}

        vector = await self._embed(query)
        matches = await self._query(
            vector=vector,
            top_k=top_k,
            include_metadata=True,
            include_values=True,
        )
        nodes = [
            self._graph_movie(match, rank=index + 1)
            for index, match in enumerate(matches)
        ]
        ids = [match.id for match in matches]
        vectors = [match.values for match in matches]
        links = await self._graph_call(self._graph.search_links, ids, vectors)
        result = {
            "nodes": nodes,
            "links": links,
            "query": query,
            "totalResults": len(nodes),
            "cached": False,
        }
        await self._store(key, result, self._search_cache_ttl)
        return result

    async def movie_catalog(self) -> dict:
        key, cached = await self._cached(
            "catalog",
            {
                "top_k": 500,
                "graph_threshold": self._graph.CATALOG_THRESHOLD,
            },
        )
        if cached is not None:
            return cached

        matches = await self._query(
            vector=[0.1] * self._embedding_dimension,
            top_k=500,
            include_metadata=True,
            include_values=True,
        )
        matches = [
            match
            for match in matches
            if (match.metadata.get("poster_path", "") or "").strip()
        ]
        nodes = [self._catalog_movie(match) for match in matches]
        ids = [match.id for match in matches]
        vectors = [match.values for match in matches]
        links = await self._graph_call(self._graph.catalog_links, ids, vectors)
        result = {
            "movies": nodes,
            "nodes": nodes,
            "links": links,
            "total": len(nodes),
        }
        await self._store(key, result, self._catalog_cache_ttl)
        return result

    async def engine_search(self, query: str) -> dict:
        query = CacheRepository.normalize_query(query)
        key, cached = await self._cached(
            "engine-search",
            {"query": query, "top_k": 25},
        )
        if cached is not None:
            return cached

        vector = await self._embed(query)
        matches = await self._query(
            vector=vector,
            top_k=25,
            include_metadata=True,
        )
        result = {
            "results": [
                self._engine_movie(match, rank=index + 1)
                for index, match in enumerate(matches)
            ],
            "query": query,
        }
        await self._store(key, result, self._search_cache_ttl)
        return result

    async def similar_movies(self, movie_id: str) -> dict:
        key, cached = await self._cached(
            "similar",
            {
                "movie_id": movie_id,
                "neighbor_count": 31,
                "graph_threshold": self._graph.NEIGHBOR_THRESHOLD,
            },
        )
        if cached is not None:
            return cached

        seed = await self._find_by_id(movie_id)
        if seed is None:
            raise MovieNotFoundError(movie_id)

        matches = await self._query(
            vector=seed.values,
            top_k=31,
            include_metadata=True,
            include_values=True,
        )
        nodes = [self._neighbor_movie(match, central_id=seed.id) for match in matches]
        ids = [match.id for match in matches]
        vectors = [match.values for match in matches]
        links = await self._graph_call(
            self._graph.neighbor_links,
            ids,
            vectors,
            movie_id,
        )
        result = {
            "nodes": nodes,
            "links": links,
            "centralNodeId": movie_id,
        }
        await self._store(key, result, self._similar_cache_ttl)
        return result

    @staticmethod
    def _metadata(match: Any) -> dict:
        return match.metadata or {}

    @classmethod
    def _browse_movie(cls, match: Any) -> dict:
        metadata = cls._metadata(match)
        return {
            "id": match.id,
            "title": metadata.get("title", "Unknown"),
            "poster": metadata.get("poster_path", ""),
            "overview": metadata.get("overview", ""),
            "rating": metadata.get("rating", 0.0),
            "genres": metadata.get("genres", "Unknown"),
            "release_date": metadata.get("release_date", "Unknown"),
            "language": metadata.get("original_language", "en"),
            "popularity": metadata.get("popularity", 0.0),
            "score": float(match.score),
        }

    @classmethod
    def _graph_movie(cls, match: Any, rank: int) -> dict:
        movie = cls._browse_movie(match)
        metadata = cls._metadata(match)
        movie.update(
            {
                "val": metadata.get("rating", 5.0) * 2,
                "isSearchResult": True,
                "relevanceRank": rank,
            }
        )
        return movie

    @classmethod
    def _catalog_movie(cls, match: Any) -> dict:
        metadata = cls._metadata(match)
        return {
            "id": match.id,
            "title": metadata.get("title", "Unknown"),
            "poster": metadata.get("poster_path", ""),
            "overview": metadata.get("overview", ""),
            "rating": metadata.get("rating", 0.0),
            "val": metadata.get("rating", 5.0) * 2,
            "genres": metadata.get("genres", "Unknown"),
            "release_date": metadata.get("release_date", "Unknown"),
            "language": metadata.get("original_language", "en"),
            "popularity": metadata.get("popularity", 0.0),
            "group": 1,
        }

    @classmethod
    def _engine_movie(cls, match: Any, rank: int) -> dict:
        metadata = cls._metadata(match)
        return {
            "id": match.id,
            "title": metadata.get("title", "Unknown"),
            "poster": metadata.get("poster_path", ""),
            "overview": metadata.get("overview", ""),
            "rating": metadata.get("rating", 0.0),
            "val": metadata.get("rating", 5.0) * 2,
            "genres": metadata.get("genres", "Unknown"),
            "release_date": metadata.get("release_date", "Unknown"),
            "language": metadata.get("original_language", "en"),
            "popularity": metadata.get("popularity", 0.0),
            "vote_count": metadata.get("vote_count", 100),
            "score": float(match.score),
            "isSearchResult": True,
            "relevanceRank": rank,
        }

    @classmethod
    def _neighbor_movie(cls, match: Any, central_id: str) -> dict:
        metadata = cls._metadata(match)
        return {
            "id": match.id,
            "title": metadata.get("title", "Unknown"),
            "poster": metadata.get("poster_path", ""),
            "overview": metadata.get("overview", ""),
            "rating": metadata.get("rating", 0.0),
            "val": metadata.get("rating", 5.0) * 2,
            "genres": metadata.get("genres", "Unknown"),
            "release_date": metadata.get("release_date", "Unknown"),
            "vote_count": metadata.get("vote_count", 100),
            "score": float(match.score),
            "isCentralNode": match.id == central_id,
        }

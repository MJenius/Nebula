from types import SimpleNamespace

import pytest

from backend.services.graph import GraphService
from backend.services.search import (
    MovieNotFoundError,
    SearchService,
    build_metadata_filter,
)


class FakeEmbedding:
    def __init__(self):
        self.queries = []

    async def encode(self, text):
        self.queries.append(text)
        return [1.0, 0.0]


class FakeRepository:
    def __init__(self, matches=(), seed=None):
        self.matches = list(matches)
        self.seed = seed
        self.calls = []

    async def query(self, **kwargs):
        self.calls.append(kwargs)
        return self.matches

    async def find_by_id(self, movie_id):
        self.calls.append({"movie_id": movie_id})
        return self.seed


class FakeCache:
    def __init__(self, cached=None):
        self.entries = {} if cached is None else {"first": cached}
        self.cached = cached
        self.reads = []
        self.writes = []

    async def get_json(self, key):
        self.reads.append(key)
        if self.cached is not None:
            value, self.cached = self.cached, None
            return value
        return self.entries.get(key)

    async def set_json(self, key, result, ttl):
        self.entries[key] = result
        self.writes.append((key, result, ttl))


def match(movie_id, score=0.9, values=None, **metadata):
    return SimpleNamespace(
        id=movie_id,
        score=score,
        values=values or [1.0, 0.0],
        metadata=metadata,
    )


def test_metadata_filter_combines_active_filters():
    assert build_metadata_filter("Drama", "2010s", 7.5, 2012) == {
        "$and": [
            {"genres": {"$eq": "Drama"}},
            {"rating": {"$gte": 7.5}},
            {"year": {"$gte": 2012}},
            {"year": {"$gte": 2010}},
            {"year": {"$lte": 2019}},
        ]
    }


@pytest.mark.asyncio
async def test_browse_embeds_query_maps_results_and_paginates():
    embedding = FakeEmbedding()
    repository = FakeRepository(
        [
            match("1", title="One", rating=8.0),
            match("2", title="Two", rating=7.0),
        ]
    )
    service = SearchService(embedding, repository, GraphService())

    result = await service.browse(query="  quiet space  ", page=2, limit=1)

    assert embedding.queries == ["quiet space"]
    assert repository.calls[0]["top_k"] == 200
    assert result["movies"][0]["title"] == "Two"
    assert result["total"] == 2
    assert result["hasMore"] is False


@pytest.mark.asyncio
async def test_browse_cache_hit_avoids_repeated_embedding_and_pinecone_work():
    embedding = FakeEmbedding()
    repository = FakeRepository([match("1", title="One")])
    cache = FakeCache()
    service = SearchService(
        embedding,
        repository,
        GraphService(),
        cache=cache,
        search_cache_ttl=123,
    )

    first = await service.browse(query=" quiet space ", genre="Drama")
    second = await service.browse(query="quiet space", genre="Drama")

    assert second == first
    assert embedding.queries == ["quiet space"]
    assert len(repository.calls) == 1
    assert len(cache.writes) == 1
    assert cache.writes[0][2] == 123


@pytest.mark.asyncio
async def test_legacy_search_returns_cache_hit_without_external_calls():
    embedding = FakeEmbedding()
    repository = FakeRepository()
    service = SearchService(
        embedding,
        repository,
        GraphService(),
        cache=FakeCache({"nodes": [], "links": [], "cached": False}),
    )

    result = await service.legacy_graph_search("sad robots", 20)

    assert result["cached"] is True
    assert embedding.queries == []
    assert repository.calls == []


@pytest.mark.asyncio
async def test_similar_cache_hit_avoids_repeated_pinecone_and_graph_work():
    seed = match("1", title="One")
    repository = FakeRepository(
        [seed, match("2", values=[0.9, 0.1], title="Two")], seed=seed
    )
    cache = FakeCache()
    service = SearchService(
        FakeEmbedding(),
        repository,
        GraphService(),
        cache=cache,
        similar_cache_ttl=456,
    )

    first = await service.similar_movies("1")
    second = await service.similar_movies("1")

    assert second == first
    assert len(repository.calls) == 2
    assert len(cache.writes) == 1
    assert cache.writes[0][2] == 456


@pytest.mark.asyncio
async def test_similar_movies_reports_missing_seed():
    service = SearchService(
        FakeEmbedding(),
        FakeRepository(seed=None),
        GraphService(),
    )

    with pytest.raises(MovieNotFoundError):
        await service.similar_movies("missing")

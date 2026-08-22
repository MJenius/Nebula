from types import SimpleNamespace

import pytest

from backend.repositories.cache import RATE_LIMIT_SCRIPT, CacheRepository
from backend.repositories.pinecone import PineconeRepository
from backend.services.embedding import EmbeddingService


def cache_key(payload, version="v1"):
    return CacheRepository.cache_key("search", version, payload)


def test_cache_key_is_canonical_and_accounts_for_request_inputs():
    assert CacheRepository.normalize_query("  SAD   Robots ") == "sad robots"
    left = cache_key(
        {
            "query": CacheRepository.normalize_query("  Sad Robots "),
            "filters": {"genre": "Drama", "rating": 7.0},
            "page": 1,
            "limit": 20,
        }
    )
    reordered = cache_key(
        {
            "limit": 20,
            "page": 1,
            "filters": {"rating": 7.0, "genre": "Drama"},
            "query": CacheRepository.normalize_query("Sad Robots"),
        }
    )

    assert left == reordered
    assert left.startswith("nebula:search:v1:")
    assert left != cache_key({"query": "Different", "page": 1, "limit": 20})
    assert left != cache_key({"query": "Sad Robots", "page": 2, "limit": 20})
    assert left != cache_key({"query": "Sad Robots", "page": 1, "limit": 10})
    assert left != cache_key(
        {
            "query": "Sad Robots",
            "page": 1,
            "limit": 20,
            "model": "new-model",
        }
    )
    assert left != cache_key(
        {
            "query": "Sad Robots",
            "page": 1,
            "limit": 20,
            "catalog": "v2",
        }
    )
    assert left != cache_key(
        {"query": "Sad Robots", "page": 1, "limit": 20}, version="v2"
    )


def test_similar_key_changes_with_relevant_graph_parameters():
    base = {"movie_id": "42", "neighbor_count": 31, "graph_threshold": 0.75}

    assert cache_key(base) == cache_key(dict(reversed(list(base.items()))))
    assert cache_key(base) != cache_key({**base, "neighbor_count": 20})
    assert cache_key(base) != cache_key({**base, "graph_threshold": 0.8})


@pytest.mark.asyncio
async def test_cache_read_failure_and_malformed_data_are_safe_misses():
    class FailingRedis:
        async def get(self, key):
            raise ConnectionError("offline")

    class MalformedRedis:
        async def get(self, key):
            return "not-json"

    repository = object.__new__(CacheRepository)
    repository._redis = FailingRedis()
    assert await repository.get_json("key") is None

    repository._redis = MalformedRedis()
    assert await repository.get_json("key") is None


@pytest.mark.asyncio
async def test_cache_non_object_data_is_a_safe_miss():
    class WrongShapeRedis:
        async def get(self, key):
            return "[]"

    repository = object.__new__(CacheRepository)
    repository._redis = WrongShapeRedis()

    assert await repository.get_json("key") is None


@pytest.mark.asyncio
async def test_cache_write_failure_does_not_escape_repository():
    class FailingRedis:
        async def set(self, *args, **kwargs):
            raise ConnectionError("offline")

    repository = object.__new__(CacheRepository)
    repository._redis = FailingRedis()

    await repository.set_json("key", {"ok": True}, 60)


@pytest.mark.asyncio
async def test_rate_limit_increment_uses_atomic_script_and_returns_ttl():
    class FakeRedis:
        async def eval(self, script, key_count, key, window):
            assert script == RATE_LIMIT_SCRIPT
            assert key_count == 1
            assert key == "limit-key"
            assert window == 60
            return [20, 37]

    repository = object.__new__(CacheRepository)
    repository._redis = FakeRedis()

    assert await repository.increment_rate_limit("limit-key", 60) == (20, 37)


@pytest.mark.asyncio
async def test_rate_limit_redis_failure_fails_open():
    class FailingRedis:
        async def eval(self, *args):
            raise ConnectionError("offline")

    repository = object.__new__(CacheRepository)
    repository._redis = FailingRedis()

    assert await repository.increment_rate_limit("limit-key", 60) is None


@pytest.mark.asyncio
async def test_pinecone_repository_owns_query_mapping():
    class FakeIndex:
        def __init__(self):
            self.kwargs = None

        def query(self, **kwargs):
            self.kwargs = kwargs
            return SimpleNamespace(matches=["match"])

    index = FakeIndex()
    repository = PineconeRepository(index, namespace="catalog-v2")

    matches = await repository.query(
        vector=[1.0, 0.0],
        top_k=5,
        metadata_filter={"year": {"$gte": 2000}},
    )

    assert matches == ["match"]
    assert index.kwargs == {
        "top_k": 5,
        "include_metadata": True,
        "include_values": False,
        "vector": [1.0, 0.0],
        "filter": {"year": {"$gte": 2000}},
        "namespace": "catalog-v2",
    }


@pytest.mark.asyncio
async def test_pinecone_readiness_requires_active_namespace_vectors():
    class FakeIndex:
        def __init__(self):
            self.count = 0

        def describe_index_stats(self):
            return {"namespaces": {"catalog-v2": {"vector_count": self.count}}}

    index = FakeIndex()
    repository = PineconeRepository(index, namespace="catalog-v2")
    assert await repository.ping() is False
    index.count = 10
    assert await repository.ping() is True


@pytest.mark.asyncio
async def test_embedding_service_converts_model_output_to_floats():
    class FakeModel:
        def encode(self, text):
            assert text == "quiet space"
            return [1, 2]

    assert await EmbeddingService(FakeModel()).encode("quiet space") == [1.0, 2.0]

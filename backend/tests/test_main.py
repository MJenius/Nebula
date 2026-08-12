from httpx import ASGITransport, AsyncClient
import pytest

from backend.config import Settings
from backend.dependencies import get_search_service
from backend.main import create_app


@pytest.mark.asyncio
async def test_home_endpoint():
    app = create_app(Settings(testing=True))
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/")

    assert response.status_code == 200
    assert response.json() == {
        "message": "Nebula API is running. Go to /docs for swagger UI."
    }


def test_api_paths_remain_compatible_without_user_data_routes():
    app = create_app(Settings(testing=True))
    paths = {route.path for route in app.routes}

    assert {
        "/",
        "/api/search",
        "/search",
        "/movies",
        "/graph",
        "/browse",
        "/engine/search",
        "/engine/similar/{movie_id}",
    } <= paths
    assert "/api/watchlist" not in paths
    assert "/api/recommendations/state" not in paths


@pytest.mark.asyncio
async def test_testing_lifespan_skips_external_initialization():
    app = create_app(Settings(testing=True))

    async with app.router.lifespan_context(app):
        assert app.state.embedding_service is None
        assert app.state.pinecone_repository is None
        assert app.state.cache_repository is None
        assert app.state.search_service is None


@pytest.mark.asyncio
async def test_search_router_uses_injected_service():
    class FakeSearchService:
        async def browse(self, **params):
            return {"movies": [], "query": params["query"]}

    app = create_app(Settings(testing=True))
    app.dependency_overrides[get_search_service] = lambda: FakeSearchService()
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/search?q=quiet+space")

    assert response.status_code == 200
    assert response.json() == {"movies": [], "query": "quiet space"}


@pytest.mark.asyncio
async def test_lifespan_builds_and_closes_infrastructure(monkeypatch):
    class FakeCache:
        def __init__(self):
            self.closed = False

        async def close(self):
            self.closed = True

    cache = FakeCache()
    embedding = object()
    movies = object()

    monkeypatch.setattr(
        "backend.main.CacheRepository.from_url",
        lambda redis_url: cache,
    )
    monkeypatch.setattr("backend.main._load_embedding", lambda settings: embedding)
    monkeypatch.setattr("backend.main._load_movies", lambda settings: movies)

    app = create_app(Settings(testing=False))
    async with app.router.lifespan_context(app):
        assert app.state.cache_repository is cache
        assert app.state.embedding_service is embedding
        assert app.state.pinecone_repository is movies
        assert app.state.search_service is not None
        assert cache.closed is False

    assert cache.closed is True

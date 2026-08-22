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


def test_api_paths_keep_semantic_compatibility_and_add_user_data_routes():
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
    assert {
        "/api/users/me",
        "/api/users/search",
        "/api/users/{username}",
        "/api/watchlist",
        "/api/users/{username}/diary",
        "/api/watchlist/{movie_id}",
        "/api/diary",
        "/api/diary/{entry_id}",
    } <= paths
    assert {
        "/api/users/{user_id}/follow",
        "/api/users/{user_id}/relationship",
        "/api/users/{user_id}/friend-requests",
        "/api/friend-requests/{request_id}/accept",
        "/api/friend-requests/{request_id}/reject",
        "/api/friend-requests/{request_id}/cancel",
        "/api/notifications",
        "/api/notifications/unread-count",
        "/api/notifications/read-all",
        "/api/notifications/{notification_id}",
        "/api/notifications/{notification_id}/read",
    } <= paths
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
async def test_database_auth_requires_jwt_secret():
    app = create_app(
        Settings(
            testing=True,
            database_url="postgresql+asyncpg://user:password@localhost/nebula",
        )
    )

    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        async with app.router.lifespan_context(app):
            pass


@pytest.mark.asyncio
async def test_samesite_none_requires_secure_cookie():
    app = create_app(
        Settings(
            testing=True,
            database_url="postgresql+asyncpg://user:password@localhost/nebula",
            jwt_secret="x" * 32,
            refresh_cookie_samesite="none",
        )
    )

    with pytest.raises(RuntimeError, match="REFRESH_COOKIE_SECURE"):
        async with app.router.lifespan_context(app):
            pass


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

    class FakeDatabase:
        def __init__(self):
            self.closed = False

        async def close(self):
            self.closed = True

    database = FakeDatabase()
    embedding = object()
    movies = object()

    monkeypatch.setattr(
        "backend.main.CacheRepository.from_url",
        lambda redis_url: cache,
    )
    monkeypatch.setattr("backend.main._load_embedding", lambda settings: embedding)
    monkeypatch.setattr("backend.main._load_movies", lambda settings: movies)
    monkeypatch.setattr(
        "backend.main.create_database",
        lambda settings: database,
    )

    app = create_app(Settings(testing=False))
    async with app.router.lifespan_context(app):
        assert app.state.cache_repository is cache
        assert app.state.embedding_service is embedding
        assert app.state.pinecone_repository is movies
        assert app.state.search_service is not None
        assert app.state.database is database
        assert cache.closed is False
        assert database.closed is False

    assert cache.closed is True
    assert database.closed is True

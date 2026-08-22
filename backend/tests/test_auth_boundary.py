from httpx import ASGITransport, AsyncClient
import pytest

from backend.config import Settings
from backend.dependencies import get_search_service, semantic_rate_limiter
from backend.main import create_app


class PublicSearchService:
    async def browse(self, **params):
        return {"movies": [], "query": params["query"]}

    async def legacy_graph_search(self, query, top_k):
        return {
            "nodes": [],
            "links": [],
            "query": query,
            "totalResults": 0,
            "cached": True,
        }

    async def movie_catalog(self):
        return {"movies": [], "nodes": [], "links": [], "total": 0}

    async def engine_search(self, query):
        return {"results": [], "query": query}

    async def similar_movies(self, movie_id):
        return {"nodes": [], "links": [], "centralNodeId": movie_id}


def public_app():
    app = create_app(Settings(testing=True))
    app.dependency_overrides[get_search_service] = PublicSearchService
    app.dependency_overrides[semantic_rate_limiter] = lambda: None
    return app


def test_openapi_protects_only_authenticated_auth_routes():
    schema = public_app().openapi()

    schemes = schema["components"]["securitySchemes"]
    assert schemes["HTTPBearer"] == {"type": "http", "scheme": "bearer"}
    assert schema["paths"]["/api/auth/me"]["get"]["security"]
    assert schema["paths"]["/api/auth/logout-all"]["post"]["security"]
    for path in (
        "/api/search",
        "/search",
        "/movies",
        "/graph",
        "/browse",
        "/engine/search",
        "/engine/similar/{movie_id}",
    ):
        for operation in schema["paths"][path].values():
            assert not operation.get("security")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "path", "json"),
    [
        ("GET", "/api/search?q=quiet+space", None),
        ("POST", "/search", {"query": "quiet space", "top_k": 5}),
        ("GET", "/movies", None),
        ("GET", "/graph", None),
        ("GET", "/browse", None),
        ("POST", "/engine/search", {"query": "quiet space"}),
        ("GET", "/engine/similar/42", None),
    ],
)
async def test_semantic_routes_ignore_bearer_tokens(method, path, json):
    transport = ASGITransport(app=public_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.request(
            method,
            path,
            json=json,
            headers={"Authorization": "Bearer not-a-jwt"},
        )

    assert response.status_code == 200

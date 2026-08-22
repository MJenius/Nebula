import re

from httpx import ASGITransport, AsyncClient
import pytest

from backend.config import Settings
from backend.main import create_app


class Dependency:
    def __init__(self, healthy=True):
        self.healthy = healthy

    async def ping(self):
        return self.healthy


@pytest.mark.asyncio
async def test_liveness_and_request_id_generation_and_propagation():
    app = create_app(Settings(testing=True))
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        generated = await client.get("/health/live")
        propagated = await client.get(
            "/health/live", headers={"X-Request-ID": "client-request_123"}
        )
        bounded = await client.get("/health/live", headers={"X-Request-ID": "x" * 1000})

    assert generated.json() == {"status": "live"}
    assert re.fullmatch(r"[0-9a-f-]{36}", generated.headers["x-request-id"])
    assert propagated.headers["x-request-id"] == "client-request_123"
    assert bounded.headers["x-request-id"] != "x" * 1000


@pytest.mark.asyncio
async def test_readiness_requires_postgres_model_and_pinecone_but_not_redis():
    app = create_app(Settings(testing=True))
    app.state.database = Dependency()
    app.state.embedding_service = object()
    app.state.pinecone_repository = Dependency()
    app.state.cache_repository = None
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        ready = await client.get("/health/ready")
        app.state.database = Dependency(False)
        unavailable = await client.get("/health/ready")

    assert ready.status_code == 200
    assert ready.json() == {
        "status": "ready",
        "dependencies": {
            "postgres": "ok",
            "embedding_model": "ok",
            "pinecone": "ok",
            "redis": "degraded",
        },
    }
    assert unavailable.status_code == 503
    assert unavailable.json()["dependencies"]["postgres"] == "unavailable"


@pytest.mark.asyncio
async def test_safe_error_envelope_hides_unexpected_exception_and_has_request_id():
    app = create_app(Settings(testing=True))

    @app.get("/test/explode")
    async def explode():
        raise RuntimeError("database password must never leak")

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/test/explode", headers={"X-Request-ID": "safe-request-id"}
        )

    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "INTERNAL_ERROR",
            "message": "An unexpected error occurred",
            "request_id": "safe-request-id",
        }
    }
    assert "password" not in response.text


@pytest.mark.asyncio
async def test_expected_errors_and_metrics_use_stable_public_contracts():
    app = create_app(Settings(testing=True))
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        missing = await client.get(
            "/not-a-route", headers={"X-Request-ID": "missing-id"}
        )
        await client.get("/health/live")
        metrics = await client.get("/metrics")

    assert missing.json() == {
        "error": {
            "code": "RESOURCE_NOT_FOUND",
            "message": "Not Found",
            "request_id": "missing-id",
        }
    }
    assert "nebula_http_requests_total" in metrics.text
    assert 'path="/health/live"' in metrics.text


def test_runtime_configuration_rejects_unsafe_values():
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        Settings(
            database_url="postgresql+asyncpg://user:password@db/nebula",
            jwt_secret="short",
        ).validate_runtime()
    with pytest.raises(RuntimeError, match="REDIS_URL"):
        Settings(redis_url="http://not-redis").validate_runtime()
    with pytest.raises(RuntimeError, match="positive"):
        Settings(semantic_rate_limit=0).validate_runtime()

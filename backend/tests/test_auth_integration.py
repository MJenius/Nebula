import asyncio
import os
import uuid
from datetime import datetime, timedelta, timezone

from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import select, text
from sqlalchemy.engine import make_url

from backend.config import Settings
from backend.database import Database
from backend.main import create_app
from backend.models import RefreshSession, User
from backend.security import TokenService


pytestmark = pytest.mark.db
SECRET = "test-only-secret-that-is-longer-than-thirty-two-characters"
COOKIE = "nebula_refresh"


@pytest.fixture(scope="session")
def auth_database_url():
    url = os.getenv("NEBULA_TEST_DATABASE_URL")
    if not url:
        pytest.skip("NEBULA_TEST_DATABASE_URL is not configured")
    parsed = make_url(url)
    if not parsed.database or not parsed.database.endswith("_test"):
        pytest.fail("NEBULA_TEST_DATABASE_URL must name a dedicated *_test database")
    if url == os.getenv("DATABASE_URL"):
        pytest.fail("Test and application database URLs must differ")

    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", url)
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    yield url
    command.downgrade(config, "base")


@pytest.fixture
async def auth_client(auth_database_url):
    cleaner = Database(
        auth_database_url,
        pool_size=1,
        max_overflow=0,
        pool_timeout=5,
        pool_recycle=300,
    )
    async with cleaner.engine.begin() as connection:
        await connection.execute(text("TRUNCATE TABLE users CASCADE"))
    await cleaner.close()

    settings = Settings(
        testing=True,
        database_url=auth_database_url,
        jwt_secret=SECRET,
    )
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client, app


async def register(
    client: AsyncClient,
    *,
    email: str = "person@example.com",
    username: str = "person",
    password: str = "a secure test password",
):
    return await client.post(
        "/api/auth/register",
        json={"email": email, "username": username, "password": password},
    )


async def login(
    client: AsyncClient,
    *,
    identifier: str = "person@example.com",
    password: str = "a secure test password",
):
    return await client.post(
        "/api/auth/login",
        json={"identifier": identifier, "password": password},
    )


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def refresh_cookie(token: str) -> dict[str, str]:
    return {"Cookie": f"{COOKIE}={token}"}


@pytest.mark.asyncio
async def test_registration_normalizes_identity_and_never_serializes_hash(auth_client):
    client, app = auth_client
    response = await register(
        client,
        email="Person@Example.COM",
        username="  Movie_Fan  ",
    )

    assert response.status_code == 201
    assert response.json()["email"] == "person@example.com"
    assert response.json()["username"] == "movie_fan"
    assert "password" not in response.text
    async with app.state.database.session() as session:
        user = await session.scalar(select(User))
        assert user.password_hash.startswith("$argon2id$")


@pytest.mark.asyncio
async def test_registration_rejects_duplicate_email_and_username(auth_client):
    client, _ = auth_client
    assert (await register(client)).status_code == 201

    duplicate_email = await register(
        client,
        email="PERSON@example.com",
        username="someone_else",
    )
    duplicate_username = await register(
        client,
        email="other@example.com",
        username="PERSON",
    )

    assert duplicate_email.status_code == 409
    assert duplicate_username.status_code == 409


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload",
    [
        {
            "email": "not-email",
            "username": "person",
            "password": "long enough password",
        },
        {
            "email": "person@example.com",
            "username": "bad-name",
            "password": "long enough password",
        },
        {"email": "person@example.com", "username": "person", "password": "too short"},
    ],
)
async def test_registration_validates_payload(auth_client, payload):
    client, _ = auth_client
    assert (await client.post("/api/auth/register", json=payload)).status_code == 422


@pytest.mark.asyncio
async def test_login_accepts_email_or_username_and_sets_safe_cookie(auth_client):
    client, _ = auth_client
    await register(client)

    by_email = await login(client, identifier="PERSON@EXAMPLE.COM")
    by_username = await login(client, identifier="PERSON")

    assert by_email.status_code == 200
    assert by_username.status_code == 200
    assert by_email.json()["token_type"] == "bearer"
    assert by_email.json()["access_token"]
    cookie = by_email.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "path=/api/auth" in cookie
    assert "max-age=" in cookie and "expires=" in cookie
    assert "secure" not in cookie


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("identifier", "password"),
    [
        ("person@example.com", "wrong"),
        ("missing@example.com", "a secure test password"),
    ],
)
async def test_login_uses_generic_invalid_credentials(
    auth_client, identifier, password
):
    client, _ = auth_client
    await register(client)
    response = await login(client, identifier=identifier, password=password)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_INVALID_CREDENTIALS"
    assert response.json()["error"]["message"] == "Invalid authentication credentials"


@pytest.mark.asyncio
async def test_inactive_user_cannot_login_or_use_access_token(auth_client):
    client, app = auth_client
    registered = await register(client)
    user_id = uuid.UUID(registered.json()["id"])
    async with app.state.database.session() as session:
        user = await session.get(User, user_id)
        user.is_active = False
        await session.commit()

    assert (await login(client)).status_code == 401
    access, _ = app.state.auth_service.tokens.create_access_token(user_id)
    assert (await client.get("/api/auth/me", headers=bearer(access))).status_code == 401


@pytest.mark.asyncio
async def test_me_requires_valid_access_and_returns_safe_user(auth_client):
    client, _ = auth_client
    await register(client)
    signed_in = await login(client)
    response = await client.get(
        "/api/auth/me",
        headers=bearer(signed_in.json()["access_token"]),
    )

    assert response.status_code == 200
    assert response.json()["email"] == "person@example.com"
    assert "password" not in response.text
    missing = await client.get("/api/auth/me")
    assert missing.status_code == 401
    assert missing.headers["www-authenticate"] == "Bearer"


@pytest.mark.asyncio
async def test_me_rejects_expired_and_unknown_user_tokens(auth_client):
    client, app = auth_client
    await register(client)
    async with app.state.database.session() as session:
        user = await session.scalar(select(User))
    expired, _ = app.state.auth_service.tokens.create_access_token(
        user.id,
        now=datetime.now(timezone.utc) - timedelta(hours=1),
    )
    unknown, _ = app.state.auth_service.tokens.create_access_token(uuid.uuid4())

    assert (
        await client.get("/api/auth/me", headers=bearer(expired))
    ).status_code == 401
    assert (
        await client.get("/api/auth/me", headers=bearer(unknown))
    ).status_code == 401
    assert (
        await client.get("/api/auth/me", headers=bearer("malformed"))
    ).status_code == 401


@pytest.mark.asyncio
async def test_refresh_rotates_session_and_preserves_family_expiry(auth_client):
    client, app = auth_client
    await register(client)
    signed_in = await login(client)
    old_raw = client.cookies.get(COOKIE)
    old_hash = TokenService.hash_refresh_token(old_raw)
    async with app.state.database.session() as session:
        old = await session.scalar(
            select(RefreshSession).where(RefreshSession.token_hash == old_hash)
        )
        old_expiry = old.expires_at
        family_id = old.family_id

    response = await client.post("/api/auth/refresh")
    new_raw = client.cookies.get(COOKIE)

    assert response.status_code == 200
    assert response.json()["access_token"] != signed_in.json()["access_token"]
    assert new_raw != old_raw
    async with app.state.database.session() as session:
        rows = list(
            (
                await session.scalars(
                    select(RefreshSession).order_by(RefreshSession.created_at)
                )
            ).all()
        )
    assert len(rows) == 2
    assert rows[0].revoked_at is not None
    assert rows[0].replaced_by_id == rows[1].id
    assert rows[1].family_id == family_id
    assert rows[1].expires_at == old_expiry


@pytest.mark.asyncio
async def test_refresh_reuse_revokes_the_replacement_family(auth_client):
    client, _ = auth_client
    await register(client)
    await login(client)
    token_a = client.cookies.get(COOKIE)
    assert (await client.post("/api/auth/refresh")).status_code == 200
    token_b = client.cookies.get(COOKIE)

    assert (
        await client.post("/api/auth/refresh", headers=refresh_cookie(token_a))
    ).status_code == 401
    assert (
        await client.post("/api/auth/refresh", headers=refresh_cookie(token_b))
    ).status_code == 401


@pytest.mark.asyncio
async def test_refresh_rejects_missing_unknown_expired_and_revoked_tokens(auth_client):
    client, app = auth_client
    assert (await client.post("/api/auth/refresh")).status_code == 401
    assert (
        await client.post(
            "/api/auth/refresh",
            headers=refresh_cookie("unknown-token"),
        )
    ).status_code == 401

    await register(client)
    await login(client)
    raw = client.cookies.get(COOKIE)
    token_hash = TokenService.hash_refresh_token(raw)
    async with app.state.database.session() as session:
        stored = await session.scalar(
            select(RefreshSession).where(RefreshSession.token_hash == token_hash)
        )
        stored.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        await session.commit()
    assert (
        await client.post("/api/auth/refresh", headers=refresh_cookie(raw))
    ).status_code == 401

    await login(client)
    revoked_raw = client.cookies.get(COOKIE)
    async with app.state.database.session() as session:
        stored = await session.scalar(
            select(RefreshSession).where(
                RefreshSession.token_hash
                == TokenService.hash_refresh_token(revoked_raw)
            )
        )
        stored.revoked_at = datetime.now(timezone.utc)
        await session.commit()
    assert (
        await client.post("/api/auth/refresh", headers=refresh_cookie(revoked_raw))
    ).status_code == 401


@pytest.mark.asyncio
async def test_concurrent_refresh_allows_one_rotation_then_revokes_family(auth_client):
    client, app = auth_client
    await register(client)
    await login(client)
    token_a = client.cookies.get(COOKIE)
    transport = ASGITransport(app=app)

    async with (
        AsyncClient(transport=transport, base_url="http://test") as first,
        AsyncClient(transport=transport, base_url="http://test") as second,
    ):
        responses = await asyncio.gather(
            first.post("/api/auth/refresh", headers=refresh_cookie(token_a)),
            second.post("/api/auth/refresh", headers=refresh_cookie(token_a)),
        )
    assert sorted(response.status_code for response in responses) == [200, 401]
    replacement = next(
        response for response in responses if response.status_code == 200
    )
    token_b = replacement.cookies.get(COOKIE)
    assert (
        await client.post("/api/auth/refresh", headers=refresh_cookie(token_b))
    ).status_code == 401


@pytest.mark.asyncio
async def test_logout_revokes_refresh_but_not_already_issued_access(auth_client):
    client, _ = auth_client
    await register(client)
    signed_in = await login(client)
    raw = client.cookies.get(COOKIE)
    access = signed_in.json()["access_token"]

    response = await client.post("/api/auth/logout")

    assert response.status_code == 200
    assert response.json() == {"message": "Logged out"}
    assert "max-age=0" in response.headers["set-cookie"].lower()
    assert (
        await client.post("/api/auth/refresh", headers=refresh_cookie(raw))
    ).status_code == 401
    assert (await client.get("/api/auth/me", headers=bearer(access))).status_code == 200


@pytest.mark.asyncio
async def test_logout_all_revokes_every_user_session(auth_client):
    client, _ = auth_client
    await register(client)
    first = await login(client)
    token_a = client.cookies.get(COOKIE)
    second = await login(client)
    token_b = client.cookies.get(COOKIE)

    response = await client.post(
        "/api/auth/logout-all",
        headers=bearer(second.json()["access_token"]),
    )

    assert response.status_code == 200
    assert (
        await client.post("/api/auth/refresh", headers=refresh_cookie(token_a))
    ).status_code == 401
    assert (
        await client.post("/api/auth/refresh", headers=refresh_cookie(token_b))
    ).status_code == 401
    assert first.json()["access_token"] != second.json()["access_token"]


class RejectingRateLimitCache:
    async def increment_rate_limit(self, key, window):
        return 10_000, window


@pytest.mark.asyncio
async def test_register_login_and_refresh_apply_abuse_limits(auth_client):
    client, app = auth_client
    app.state.cache_repository = RejectingRateLimitCache()
    blocked_register = await register(client)
    assert blocked_register.status_code == 429
    assert blocked_register.json()["error"]["code"] == "RATE_LIMITED"
    assert blocked_register.json()["error"]["message"] == "Rate limit exceeded"
    assert blocked_register.headers["retry-after"] == "3600"

    app.state.cache_repository = None
    assert (await register(client)).status_code == 201

    app.state.cache_repository = RejectingRateLimitCache()
    blocked_known = await login(client)
    blocked_unknown = await login(client, identifier="missing@example.com")
    assert blocked_known.status_code == blocked_unknown.status_code == 429
    assert (
        blocked_known.json()["error"]["code"] == blocked_unknown.json()["error"]["code"]
    )
    assert (
        blocked_known.json()["error"]["message"]
        == blocked_unknown.json()["error"]["message"]
    )

    app.state.cache_repository = None
    assert (await login(client)).status_code == 200
    app.state.cache_repository = RejectingRateLimitCache()
    blocked_refresh = await client.post("/api/auth/refresh")
    assert blocked_refresh.status_code == 429
    assert blocked_refresh.headers["retry-after"] == "60"

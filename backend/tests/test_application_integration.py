import asyncio
import os

from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url

from backend.config import Settings
from backend.database import Database
from backend.main import create_app
from backend.models import WatchlistEntry


pytestmark = pytest.mark.db
SECRET = "test-only-secret-that-is-longer-than-thirty-two-characters"


@pytest.fixture(scope="session")
def application_database_url():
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
async def application_client(application_database_url):
    cleaner = Database(
        application_database_url,
        pool_size=1,
        max_overflow=0,
        pool_timeout=5,
        pool_recycle=300,
    )
    async with cleaner.engine.begin() as connection:
        await connection.execute(text("TRUNCATE TABLE users CASCADE"))
    await cleaner.close()

    app = create_app(
        Settings(
            testing=True,
            database_url=application_database_url,
            jwt_secret=SECRET,
        )
    )
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client, app


async def account(
    client: AsyncClient,
    email: str,
    username: str,
) -> tuple[dict, str]:
    registered = await client.post(
        "/api/auth/register",
        json={
            "email": email,
            "username": username,
            "password": "a secure test password",
        },
    )
    assert registered.status_code == 201
    logged_in = await client.post(
        "/api/auth/login",
        json={
            "identifier": email,
            "password": "a secure test password",
        },
    )
    assert logged_in.status_code == 200
    return registered.json(), logged_in.json()["access_token"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_private_and_public_profiles_have_deliberate_fields(application_client):
    client, _ = application_client
    user, token = await account(client, "person@example.com", "person")

    private = await client.get("/api/users/me", headers=bearer(token))
    public = await client.get("/api/users/PERSON")

    assert private.status_code == 200
    assert private.json()["email"] == "person@example.com"
    assert "password" not in private.text
    assert public.status_code == 200
    assert public.json()["id"] == user["id"]
    assert public.json()["diary_count"] == 0
    assert "email" not in public.json()
    assert "is_active" not in public.json()
    assert (await client.get("/api/users/me")).status_code == 401


@pytest.mark.asyncio
async def test_profile_update_is_username_only_and_enforces_uniqueness(
    application_client,
):
    client, _ = application_client
    _, first_token = await account(client, "first@example.com", "first")
    await account(client, "second@example.com", "second")

    updated = await client.patch(
        "/api/users/me",
        headers=bearer(first_token),
        json={"username": "  New_Name  "},
    )
    duplicate = await client.patch(
        "/api/users/me",
        headers=bearer(first_token),
        json={"username": "SECOND"},
    )
    forbidden_field = await client.patch(
        "/api/users/me",
        headers=bearer(first_token),
        json={"username": "valid_name", "email": "changed@example.com"},
    )

    assert updated.status_code == 200
    assert updated.json()["username"] == "new_name"
    assert duplicate.status_code == 409
    assert forbidden_field.status_code == 422


@pytest.mark.asyncio
async def test_user_search_is_case_insensitive_bounded_prefix_search(
    application_client,
):
    client, _ = application_client
    await account(client, "alpha@example.com", "alpha")
    await account(client, "alpine@example.com", "alpine")
    await account(client, "beta@example.com", "beta")

    response = await client.get("/api/users/search?q=AL&limit=1")

    assert response.status_code == 200
    assert len(response.json()["items"]) == 1
    assert response.json()["items"][0]["username"].startswith("al")
    assert "email" not in response.json()["items"][0]
    assert (await client.get("/api/users/search?q=a&limit=10")).status_code == 422
    assert (await client.get("/api/users/search?q=al&limit=26")).status_code == 422


@pytest.mark.asyncio
async def test_watchlist_add_list_duplicate_remove_and_snapshot(application_client):
    client, _ = application_client
    _, token = await account(client, "watch@example.com", "watcher")
    payload = {
        "movie_id": "42",
        "title": "The Answer",
        "poster_path": "/answer.jpg",
        "release_year": 2026,
    }

    first = await client.post("/api/watchlist", headers=bearer(token), json=payload)
    duplicate = await client.post(
        "/api/watchlist",
        headers=bearer(token),
        json=payload,
    )
    listed = await client.get("/api/watchlist", headers=bearer(token))
    removed = await client.delete("/api/watchlist/42", headers=bearer(token))

    assert first.status_code == 200
    assert duplicate.status_code == 200
    assert duplicate.json()["id"] == first.json()["id"]
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["title"] == "The Answer"
    assert removed.status_code == 204
    assert (await client.get("/api/watchlist", headers=bearer(token))).json()[
        "total"
    ] == 0


@pytest.mark.asyncio
async def test_watchlist_rejects_unauthenticated_and_user_id_input(application_client):
    client, _ = application_client
    user, token = await account(client, "owner@example.com", "owner")

    assert (
        await client.post("/api/watchlist", json={"movie_id": "42"})
    ).status_code == 401
    injected = await client.post(
        "/api/watchlist",
        headers=bearer(token),
        json={"movie_id": "42", "user_id": user["id"]},
    )
    assert injected.status_code == 422


@pytest.mark.asyncio
async def test_watchlist_delete_cannot_touch_another_user(application_client):
    client, _ = application_client
    _, token_a = await account(client, "a@example.com", "user_a")
    _, token_b = await account(client, "b@example.com", "user_b")
    await client.post(
        "/api/watchlist",
        headers=bearer(token_b),
        json={"movie_id": "private-movie"},
    )

    assert (
        await client.delete(
            "/api/watchlist/private-movie",
            headers=bearer(token_a),
        )
    ).status_code == 204
    listed_b = await client.get("/api/watchlist", headers=bearer(token_b))
    assert listed_b.json()["total"] == 1


@pytest.mark.asyncio
async def test_concurrent_watchlist_add_is_idempotent(application_client):
    client, app = application_client
    user, token = await account(client, "race@example.com", "racer")
    transport = ASGITransport(app=app)
    payload = {"movie_id": "same-movie", "title": "Same"}

    async with (
        AsyncClient(transport=transport, base_url="http://test") as first,
        AsyncClient(transport=transport, base_url="http://test") as second,
    ):
        responses = await asyncio.gather(
            first.post("/api/watchlist", headers=bearer(token), json=payload),
            second.post("/api/watchlist", headers=bearer(token), json=payload),
        )

    assert [response.status_code for response in responses] == [200, 200]
    async with app.state.database.session() as session:
        count = await session.scalar(
            select(func.count())
            .select_from(WatchlistEntry)
            .where(WatchlistEntry.user_id == user["id"])
        )
    assert count == 1


@pytest.mark.asyncio
async def test_diary_create_rewatch_pagination_update_and_delete(application_client):
    client, _ = application_client
    _, token = await account(client, "diary@example.com", "diarist")
    first = await client.post(
        "/api/diary",
        headers=bearer(token),
        json={
            "movie_id": "42",
            "title": "First Watch",
            "rating": 4.0,
            "watched_at": "2026-01-01",
        },
    )
    second = await client.post(
        "/api/diary",
        headers=bearer(token),
        json={
            "movie_id": "42",
            "title": "First Watch",
            "rating": 4.5,
            "watched_at": "2026-02-01",
            "rewatch": True,
        },
    )

    page = await client.get("/api/diary?page=1&limit=1", headers=bearer(token))
    updated = await client.patch(
        f"/api/diary/{first.json()['id']}",
        headers=bearer(token),
        json={"rating": 5.0, "review": "Still excellent", "rewatch": True},
    )
    deleted = await client.delete(
        f"/api/diary/{second.json()['id']}",
        headers=bearer(token),
    )

    assert first.status_code == 201 and second.status_code == 201
    assert page.status_code == 200
    assert page.json()["total"] == 2
    assert page.json()["items"][0]["id"] == second.json()["id"]
    assert updated.json()["rating"] == 5.0
    assert updated.json()["review"] == "Still excellent"
    assert updated.json()["rewatch"] is True
    assert deleted.status_code == 204


@pytest.mark.asyncio
async def test_diary_validation_and_authentication(application_client):
    client, _ = application_client
    _, token = await account(client, "valid@example.com", "valid_user")

    invalid_rating = await client.post(
        "/api/diary",
        headers=bearer(token),
        json={"movie_id": "42", "rating": 4.2},
    )
    empty_patch = await client.patch(
        "/api/diary/00000000-0000-0000-0000-000000000001",
        headers=bearer(token),
        json={},
    )

    assert invalid_rating.status_code == 422
    assert empty_patch.status_code == 422
    assert (await client.get("/api/diary")).status_code == 401


@pytest.mark.asyncio
async def test_diary_idor_returns_404_and_preserves_foreign_entry(application_client):
    client, _ = application_client
    _, token_a = await account(client, "a@example.com", "diary_a")
    _, token_b = await account(client, "b@example.com", "diary_b")
    created = await client.post(
        "/api/diary",
        headers=bearer(token_b),
        json={"movie_id": "private", "rating": 4.0},
    )
    entry_id = created.json()["id"]

    assert (
        await client.get(f"/api/diary/{entry_id}", headers=bearer(token_a))
    ).status_code == 404
    assert (
        await client.patch(
            f"/api/diary/{entry_id}",
            headers=bearer(token_a),
            json={"review": "tampered"},
        )
    ).status_code == 404
    assert (
        await client.delete(f"/api/diary/{entry_id}", headers=bearer(token_a))
    ).status_code == 404
    preserved = await client.get(f"/api/diary/{entry_id}", headers=bearer(token_b))
    assert preserved.status_code == 200
    assert preserved.json()["review"] is None


@pytest.mark.asyncio
async def test_public_diary_exposes_safe_activity_without_authentication(
    application_client,
):
    client, _ = application_client
    _, token = await account(client, "public@example.com", "public_user")
    created = await client.post(
        "/api/diary",
        headers=bearer(token),
        json={
            "movie_id": "public-film",
            "title": "Public Film",
            "rating": 4.5,
            "review": "Visible review",
            "watched_at": "2026-08-12",
            "rewatch": True,
        },
    )
    assert created.status_code == 201

    response = await client.get("/api/users/PUBLIC_USER/diary?limit=10")

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["movie_id"] == "public-film"
    assert "user_id" not in response.json()["items"][0]
    assert (await client.get("/api/users/missing_user/diary")).status_code == 404

import asyncio
import os
import uuid

from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import delete, func, select, text
from sqlalchemy.engine import make_url

from backend.config import Settings
from backend.database import Database
from backend.main import create_app
from backend.models import Follow, FriendRequest, Notification, User


pytestmark = pytest.mark.db
SECRET = "test-only-secret-that-is-longer-than-thirty-two-characters"


@pytest.fixture(scope="session")
def social_database_url():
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
async def social_client(social_database_url):
    cleaner = Database(
        social_database_url,
        pool_size=1,
        max_overflow=0,
        pool_timeout=5,
        pool_recycle=300,
    )
    async with cleaner.engine.begin() as connection:
        await connection.execute(text("TRUNCATE TABLE users CASCADE"))
    await cleaner.close()
    app = create_app(
        Settings(testing=True, database_url=social_database_url, jwt_secret=SECRET)
    )
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client, app


async def account(client: AsyncClient, name: str) -> tuple[dict, str]:
    registered = await client.post(
        "/api/auth/register",
        json={
            "email": f"{name}@example.com",
            "username": name,
            "password": "a secure test password",
        },
    )
    assert registered.status_code == 201
    logged_in = await client.post(
        "/api/auth/login",
        json={
            "identifier": f"{name}@example.com",
            "password": "a secure test password",
        },
    )
    assert logged_in.status_code == 200
    return registered.json(), logged_in.json()["access_token"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_social_routes_require_authentication(social_client):
    client, _ = social_client
    target = uuid.uuid4()
    request_id = uuid.uuid4()
    notification_id = uuid.uuid4()
    calls = [
        client.post(f"/api/users/{target}/follow"),
        client.delete(f"/api/users/{target}/follow"),
        client.get(f"/api/users/{target}/relationship"),
        client.post(f"/api/users/{target}/friend-requests"),
        client.post(f"/api/friend-requests/{request_id}/accept"),
        client.get("/api/notifications"),
        client.patch(f"/api/notifications/{notification_id}/read"),
        client.delete(f"/api/notifications/{notification_id}"),
    ]
    assert [response.status_code for response in await asyncio.gather(*calls)] == [
        401
    ] * 8


@pytest.mark.asyncio
async def test_follow_is_idempotent_updates_counts_and_creates_one_notification(
    social_client,
):
    client, app = social_client
    follower, follower_token = await account(client, "follower")
    target, target_token = await account(client, "target")
    path = f"/api/users/{target['id']}/follow"

    first = await client.post(path, headers=bearer(follower_token))
    repeated = await client.post(path, headers=bearer(follower_token))
    profile = await client.get("/api/users/target")
    notifications = await client.get("/api/notifications", headers=bearer(target_token))

    assert first.status_code == repeated.status_code == 200
    assert repeated.json()["is_following"] is True
    assert repeated.json()["follower_count"] == 1
    assert profile.json()["follower_count"] == 1
    assert profile.json()["following_count"] == 0
    assert notifications.json()["total"] == 1
    assert notifications.json()["items"][0]["type"] == "follow"
    assert notifications.json()["items"][0]["actor_id"] == follower["id"]

    assert (await client.delete(path, headers=bearer(follower_token))).json()[
        "is_following"
    ] is False
    repeated_delete = await client.delete(path, headers=bearer(follower_token))
    assert repeated_delete.status_code == 200
    assert repeated_delete.json()["follower_count"] == 0

    async with app.state.database.session() as session:
        assert await session.scalar(select(func.count()).select_from(Follow)) == 0
        assert await session.scalar(select(func.count()).select_from(Notification)) == 1


@pytest.mark.asyncio
async def test_self_and_missing_targets_are_rejected(social_client):
    client, _ = social_client
    user, token = await account(client, "selfuser")
    headers = bearer(token)
    missing = uuid.uuid4()

    assert (
        await client.post(f"/api/users/{user['id']}/follow", headers=headers)
    ).status_code == 400
    assert (
        await client.post(f"/api/users/{user['id']}/friend-requests", headers=headers)
    ).status_code == 400
    assert (
        await client.get(f"/api/users/{missing}/relationship", headers=headers)
    ).status_code == 404
    assert (
        await client.post(f"/api/users/{missing}/friend-requests", headers=headers)
    ).status_code == 404


@pytest.mark.asyncio
async def test_friend_request_idempotency_conflict_relationship_and_notification(
    social_client,
):
    client, _ = social_client
    sender, sender_token = await account(client, "sender")
    receiver, receiver_token = await account(client, "receiver")
    path = f"/api/users/{receiver['id']}/friend-requests"

    first = await client.post(path, headers=bearer(sender_token))
    repeated = await client.post(path, headers=bearer(sender_token))
    reverse = await client.post(
        f"/api/users/{sender['id']}/friend-requests", headers=bearer(receiver_token)
    )
    outgoing = await client.get(
        f"/api/users/{receiver['id']}/relationship", headers=bearer(sender_token)
    )
    incoming = await client.get(
        f"/api/users/{sender['id']}/relationship", headers=bearer(receiver_token)
    )
    notifications = await client.get(
        "/api/notifications", headers=bearer(receiver_token)
    )

    assert first.status_code == repeated.status_code == 200
    assert first.json()["id"] == repeated.json()["id"]
    assert reverse.status_code == 409
    assert outgoing.json()["direction"] == "outgoing"
    assert incoming.json()["direction"] == "incoming"
    assert outgoing.json()["status"] == incoming.json()["status"] == "pending"
    assert notifications.json()["total"] == 1
    assert notifications.json()["items"][0]["type"] == "friend_request_received"
    assert (
        notifications.json()["items"][0]["payload"]["friend_request_id"]
        == first.json()["id"]
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("action", "actor", "expected", "illegal_action", "illegal_actor"),
    [
        ("accept", "receiver", "accepted", "cancel", "sender"),
        ("reject", "receiver", "rejected", "accept", "receiver"),
        ("cancel", "sender", "cancelled", "accept", "receiver"),
    ],
)
async def test_friend_request_valid_transitions_and_illegal_repeat(
    social_client, action, actor, expected, illegal_action, illegal_actor
):
    client, app = social_client
    sender, sender_token = await account(client, f"sender_{action}")
    receiver, receiver_token = await account(client, f"receiver_{action}")
    created = await client.post(
        f"/api/users/{receiver['id']}/friend-requests", headers=bearer(sender_token)
    )
    token = receiver_token if actor == "receiver" else sender_token
    request_path = f"/api/friend-requests/{created.json()['id']}"
    path = f"{request_path}/{action}"

    transitioned = await client.post(path, headers=bearer(token))
    repeated = await client.post(path, headers=bearer(token))
    illegal_token = receiver_token if illegal_actor == "receiver" else sender_token
    illegal = await client.post(
        f"{request_path}/{illegal_action}", headers=bearer(illegal_token)
    )

    assert transitioned.status_code == 200
    assert transitioned.json()["status"] == expected
    assert repeated.status_code == 409
    assert illegal.status_code == 409
    async with app.state.database.session() as session:
        assert await session.scalar(select(func.count()).select_from(Follow)) == 0
        assert await session.scalar(select(func.count()).select_from(Notification)) == 1


@pytest.mark.asyncio
async def test_friend_request_idor_hides_foreign_request(social_client):
    client, _ = social_client
    sender, sender_token = await account(client, "idor_sender")
    receiver, _ = await account(client, "idor_receiver")
    _, outsider_token = await account(client, "idor_outsider")
    created = await client.post(
        f"/api/users/{receiver['id']}/friend-requests", headers=bearer(sender_token)
    )
    request_id = created.json()["id"]

    for action in ("accept", "reject", "cancel"):
        response = await client.post(
            f"/api/friend-requests/{request_id}/{action}",
            headers=bearer(outsider_token),
        )
        assert response.status_code == 404


@pytest.mark.asyncio
async def test_notification_pagination_read_operations_delete_and_idor(social_client):
    client, _ = social_client
    owner, owner_token = await account(client, "notify_owner")
    first, first_token = await account(client, "notify_first")
    second, second_token = await account(client, "notify_second")
    await client.post(f"/api/users/{owner['id']}/follow", headers=bearer(first_token))
    await client.post(f"/api/users/{owner['id']}/follow", headers=bearer(second_token))

    page = await client.get(
        "/api/notifications?page=1&limit=1", headers=bearer(owner_token)
    )
    notification_id = page.json()["items"][0]["id"]
    assert page.json()["total"] == 2
    assert len(page.json()["items"]) == 1
    assert (
        await client.get("/api/notifications/unread-count", headers=bearer(owner_token))
    ).json() == {"unread_count": 2}

    for method, path in (
        ("get", f"/api/notifications/{notification_id}"),
        ("patch", f"/api/notifications/{notification_id}/read"),
        ("delete", f"/api/notifications/{notification_id}"),
    ):
        assert (
            await client.request(method, path, headers=bearer(first_token))
        ).status_code == 404

    marked = await client.patch(
        f"/api/notifications/{notification_id}/read", headers=bearer(owner_token)
    )
    assert marked.status_code == 200
    assert marked.json()["read_at"] is not None
    assert (
        await client.post("/api/notifications/read-all", headers=bearer(owner_token))
    ).status_code == 200
    assert (
        await client.get("/api/notifications/unread-count", headers=bearer(owner_token))
    ).json() == {"unread_count": 0}
    assert (
        await client.delete(
            f"/api/notifications/{notification_id}", headers=bearer(owner_token)
        )
    ).status_code == 204
    assert (
        await client.get(
            f"/api/notifications/{notification_id}", headers=bearer(owner_token)
        )
    ).status_code == 404


@pytest.mark.asyncio
async def test_deleted_actor_serializes_gracefully(social_client):
    client, app = social_client
    owner, owner_token = await account(client, "actor_owner")
    actor, actor_token = await account(client, "actor_deleted")
    await client.post(f"/api/users/{owner['id']}/follow", headers=bearer(actor_token))

    async with app.state.database.session() as session:
        await session.execute(delete(User).where(User.id == actor["id"]))
        await session.commit()

    item = (await client.get("/api/notifications", headers=bearer(owner_token))).json()[
        "items"
    ][0]
    assert item["actor_id"] is None
    assert item["actor_username"] is None
    assert item["payload"]["username_snapshot"] == "actor_deleted"


@pytest.mark.asyncio
async def test_follow_and_notification_roll_back_together(social_client):
    client, app = social_client
    actor, actor_token = await account(client, "rollback_actor")
    target, _ = await account(client, "rollback_target")
    async with app.state.database.session() as session:
        await session.execute(
            text(
                """
                CREATE FUNCTION reject_notification_insert() RETURNS trigger
                LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'notification rejected'; END; $$
            """
            )
        )
        await session.execute(
            text(
                """
                CREATE TRIGGER reject_notification BEFORE INSERT ON notifications
                FOR EACH ROW EXECUTE FUNCTION reject_notification_insert()
            """
            )
        )
        await session.commit()

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as isolated:
        response = await isolated.post(
            f"/api/users/{target['id']}/follow", headers=bearer(actor_token)
        )
    assert response.status_code == 500

    async with app.state.database.session() as session:
        count = await session.scalar(
            select(func.count())
            .select_from(Follow)
            .where(Follow.follower_id == actor["id"])
        )
        assert count == 0
        await session.execute(text("DROP TRIGGER reject_notification ON notifications"))
        await session.execute(text("DROP FUNCTION reject_notification_insert()"))
        await session.commit()


@pytest.mark.asyncio
async def test_concurrent_follow_is_idempotent_and_emits_once(social_client):
    client, app = social_client
    actor, token = await account(client, "race_follow")
    target, _ = await account(client, "race_target")
    transport = ASGITransport(app=app)
    async with (
        AsyncClient(transport=transport, base_url="http://test") as first,
        AsyncClient(transport=transport, base_url="http://test") as second,
    ):
        responses = await asyncio.gather(
            first.post(f"/api/users/{target['id']}/follow", headers=bearer(token)),
            second.post(f"/api/users/{target['id']}/follow", headers=bearer(token)),
        )
    assert sorted(response.status_code for response in responses) == [200, 200]
    async with app.state.database.session() as session:
        assert await session.scalar(select(func.count()).select_from(Follow)) == 1
        assert await session.scalar(select(func.count()).select_from(Notification)) == 1


@pytest.mark.asyncio
async def test_concurrent_reversed_friend_requests_leave_one_pending(social_client):
    client, app = social_client
    first_user, first_token = await account(client, "race_first")
    second_user, second_token = await account(client, "race_second")
    transport = ASGITransport(app=app)
    async with (
        AsyncClient(transport=transport, base_url="http://test") as first,
        AsyncClient(transport=transport, base_url="http://test") as second,
    ):
        responses = await asyncio.gather(
            first.post(
                f"/api/users/{second_user['id']}/friend-requests",
                headers=bearer(first_token),
            ),
            second.post(
                f"/api/users/{first_user['id']}/friend-requests",
                headers=bearer(second_token),
            ),
        )
    assert sorted(response.status_code for response in responses) == [200, 409]
    async with app.state.database.session() as session:
        assert (
            await session.scalar(select(func.count()).select_from(FriendRequest)) == 1
        )
        assert await session.scalar(select(func.count()).select_from(Notification)) == 1


@pytest.mark.asyncio
async def test_concurrent_accept_and_cancel_serialize(social_client):
    client, app = social_client
    sender, sender_token = await account(client, "lock_sender")
    receiver, receiver_token = await account(client, "lock_receiver")
    created = await client.post(
        f"/api/users/{receiver['id']}/friend-requests", headers=bearer(sender_token)
    )
    request_id = created.json()["id"]
    transport = ASGITransport(app=app)
    async with (
        AsyncClient(transport=transport, base_url="http://test") as first,
        AsyncClient(transport=transport, base_url="http://test") as second,
    ):
        responses = await asyncio.gather(
            first.post(
                f"/api/friend-requests/{request_id}/accept",
                headers=bearer(receiver_token),
            ),
            second.post(
                f"/api/friend-requests/{request_id}/cancel",
                headers=bearer(sender_token),
            ),
        )
    assert sorted(response.status_code for response in responses) == [200, 409]
    async with app.state.database.session() as session:
        request = await session.get(FriendRequest, request_id)
        assert request.status in {"accepted", "cancelled"}


class RejectingSocialRateLimitCache:
    async def increment_rate_limit(self, key, window):
        return 10_000, window


@pytest.mark.asyncio
async def test_follow_and_friend_request_creation_are_rate_limited(social_client):
    client, app = social_client
    actor, token = await account(client, "limited_actor")
    target, _ = await account(client, "limited_target")
    app.state.cache_repository = RejectingSocialRateLimitCache()

    follow = await client.post(
        f"/api/users/{target['id']}/follow", headers=bearer(token)
    )
    friend = await client.post(
        f"/api/users/{target['id']}/friend-requests", headers=bearer(token)
    )

    assert follow.status_code == friend.status_code == 429
    assert follow.headers["retry-after"] == "60"
    async with app.state.database.session() as session:
        assert await session.scalar(select(func.count(Follow.follower_id))) == 0
        assert await session.scalar(select(func.count(FriendRequest.id))) == 0

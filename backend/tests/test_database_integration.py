import os
from datetime import date, datetime, timezone
from decimal import Decimal

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import delete, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from backend.database import Database
from backend.models import (
    DiaryEntry,
    Follow,
    FriendRequest,
    Notification,
    RefreshSession,
    User,
    WatchlistEntry,
)


pytestmark = pytest.mark.db


@pytest.fixture(scope="session")
def migrated_database_url():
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
async def database(migrated_database_url):
    database = Database(
        migrated_database_url,
        pool_size=2,
        max_overflow=0,
        pool_timeout=5,
        pool_recycle=300,
    )
    async with database.engine.begin() as connection:
        await connection.execute(text("TRUNCATE TABLE users CASCADE"))
    yield database
    await database.close()


def user(email: str, username: str) -> User:
    return User(
        email=email,
        username=username,
        password_hash="not-a-real-password-hash",
    )


async def save(database: Database, *rows) -> None:
    async with database.session() as session:
        session.add_all(rows)
        await session.commit()


@pytest.mark.asyncio
async def test_users_enforce_case_insensitive_email_and_username(database):
    await save(database, user("person@example.com", "person"))

    with pytest.raises(IntegrityError):
        await save(database, user("PERSON@example.com", "someone_else"))

    with pytest.raises(IntegrityError):
        await save(database, user("other@example.com", "PERSON"))


@pytest.mark.asyncio
async def test_watchlist_rejects_duplicate_user_movie(database):
    owner = user("watch@example.com", "watcher")
    await save(database, owner)
    await save(database, WatchlistEntry(user_id=owner.id, movie_id="tmdb-42"))

    with pytest.raises(IntegrityError):
        await save(database, WatchlistEntry(user_id=owner.id, movie_id="tmdb-42"))


@pytest.mark.asyncio
async def test_diary_allows_rewatches_and_rejects_invalid_rating(database):
    owner = user("diary@example.com", "diarist")
    await save(database, owner)
    await save(
        database,
        DiaryEntry(
            user_id=owner.id,
            movie_id="tmdb-42",
            rating=Decimal("4.5"),
            watched_at=date(2026, 1, 1),
        ),
        DiaryEntry(
            user_id=owner.id,
            movie_id="tmdb-42",
            rating=Decimal("5.0"),
            watched_at=date(2026, 2, 1),
            is_rewatch=True,
        ),
    )

    async with database.session() as session:
        count = await session.scalar(
            select(func.count())
            .select_from(DiaryEntry)
            .where(
                DiaryEntry.user_id == owner.id,
                DiaryEntry.movie_id == "tmdb-42",
            )
        )
    assert count == 2

    with pytest.raises(IntegrityError):
        await save(
            database,
            DiaryEntry(
                user_id=owner.id,
                movie_id="tmdb-invalid",
                rating=Decimal("5.5"),
                watched_at=date(2026, 3, 1),
            ),
        )


@pytest.mark.asyncio
async def test_follows_reject_duplicates_and_self_follow(database):
    first = user("first@example.com", "first")
    second = user("second@example.com", "second")
    await save(database, first, second)
    await save(database, Follow(follower_id=first.id, following_id=second.id))

    with pytest.raises(IntegrityError):
        await save(database, Follow(follower_id=first.id, following_id=second.id))

    with pytest.raises(IntegrityError):
        await save(database, Follow(follower_id=first.id, following_id=first.id))


@pytest.mark.asyncio
async def test_friend_requests_reject_reversed_pending_pair(database):
    first = user("sender@example.com", "sender")
    second = user("receiver@example.com", "receiver")
    await save(database, first, second)
    await save(
        database,
        FriendRequest(sender_id=first.id, receiver_id=second.id),
    )

    with pytest.raises(IntegrityError):
        await save(
            database,
            FriendRequest(sender_id=second.id, receiver_id=first.id),
        )


@pytest.mark.asyncio
async def test_database_session_rolls_back_exception(database):
    doomed = user("rollback@example.com", "rollback")

    with pytest.raises(RuntimeError):
        async with database.session() as session:
            session.add(doomed)
            await session.flush()
            raise RuntimeError("abort transaction")

    async with database.session() as session:
        stored = await session.scalar(
            select(User).where(User.email == "rollback@example.com")
        )
    assert stored is None


@pytest.mark.asyncio
async def test_deleting_user_cascades_owned_rows_and_preserves_actor_history(database):
    owner = user("owner@example.com", "owner")
    actor = user("actor@example.com", "actor")
    await save(database, owner, actor)
    await save(
        database,
        RefreshSession(
            user_id=owner.id,
            token_hash="hashed-token",
            family_id=owner.id,
            expires_at=datetime(2030, 1, 1, tzinfo=timezone.utc),
        ),
        WatchlistEntry(user_id=owner.id, movie_id="tmdb-1"),
        DiaryEntry(
            user_id=owner.id,
            movie_id="tmdb-2",
            watched_at=date(2026, 1, 1),
        ),
        Follow(follower_id=owner.id, following_id=actor.id),
        FriendRequest(sender_id=owner.id, receiver_id=actor.id),
        Notification(
            user_id=actor.id,
            actor_id=owner.id,
            type="follow",
        ),
    )

    async with database.session() as session:
        await session.execute(delete(User).where(User.id == owner.id))
        await session.commit()

    async with database.session() as session:
        assert (
            await session.scalar(select(func.count()).select_from(RefreshSession)) == 0
        )
        assert (
            await session.scalar(select(func.count()).select_from(WatchlistEntry)) == 0
        )
        assert await session.scalar(select(func.count()).select_from(DiaryEntry)) == 0
        assert await session.scalar(select(func.count()).select_from(Follow)) == 0
        assert (
            await session.scalar(select(func.count()).select_from(FriendRequest)) == 0
        )
        notification = await session.scalar(select(Notification))
        assert notification is not None
        assert notification.actor_id is None

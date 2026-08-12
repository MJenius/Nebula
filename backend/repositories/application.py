import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models import DiaryEntry, Follow, User, WatchlistEntry


PublicUserRow = tuple[User, int, Any, int, int]


class ApplicationRepository:
    @staticmethod
    def _public_user_query():
        diary_count = (
            select(func.count(DiaryEntry.id))
            .where(DiaryEntry.user_id == User.id)
            .correlate(User)
            .scalar_subquery()
        )
        average_rating = (
            select(func.avg(DiaryEntry.rating))
            .where(DiaryEntry.user_id == User.id)
            .correlate(User)
            .scalar_subquery()
        )
        follower_count = (
            select(func.count())
            .select_from(Follow)
            .where(Follow.following_id == User.id)
            .correlate(User)
            .scalar_subquery()
        )
        following_count = (
            select(func.count())
            .select_from(Follow)
            .where(Follow.follower_id == User.id)
            .correlate(User)
            .scalar_subquery()
        )
        return select(
            User,
            diary_count,
            average_rating,
            follower_count,
            following_count,
        ).where(User.is_active.is_(True))

    async def private_user(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
    ) -> User | None:
        return await session.get(User, user_id)

    async def user_by_username(
        self,
        session: AsyncSession,
        username: str,
    ) -> User | None:
        return await session.scalar(
            select(User).where(func.lower(User.username) == username.lower())
        )

    async def public_user(
        self,
        session: AsyncSession,
        username: str,
    ) -> PublicUserRow | None:
        result = await session.execute(
            self._public_user_query().where(
                func.lower(User.username) == username.lower()
            )
        )
        return result.one_or_none()

    async def search_users(
        self,
        session: AsyncSession,
        query: str,
        limit: int,
    ) -> Sequence[PublicUserRow]:
        lowered = func.lower(User.username)
        result = await session.execute(
            self._public_user_query()
            .where(lowered >= query, lowered < f"{query}\x7f")
            .order_by(lowered)
            .limit(limit)
        )
        return result.all()

    async def watchlist_entry(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
        movie_id: str,
    ) -> WatchlistEntry | None:
        return await session.scalar(
            select(WatchlistEntry).where(
                WatchlistEntry.user_id == user_id,
                WatchlistEntry.movie_id == movie_id,
            )
        )

    async def watchlist_page(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
        page: int,
        limit: int,
    ) -> tuple[list[WatchlistEntry], int]:
        criteria = WatchlistEntry.user_id == user_id
        total = await session.scalar(
            select(func.count()).select_from(WatchlistEntry).where(criteria)
        )
        rows = await session.scalars(
            select(WatchlistEntry)
            .where(criteria)
            .order_by(WatchlistEntry.created_at.desc(), WatchlistEntry.id.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        return list(rows), total or 0

    async def delete_watchlist_entry(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
        movie_id: str,
    ) -> None:
        await session.execute(
            delete(WatchlistEntry).where(
                WatchlistEntry.user_id == user_id,
                WatchlistEntry.movie_id == movie_id,
            )
        )

    async def diary_entry(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
        entry_id: uuid.UUID,
    ) -> DiaryEntry | None:
        return await session.scalar(
            select(DiaryEntry).where(
                DiaryEntry.id == entry_id,
                DiaryEntry.user_id == user_id,
            )
        )

    async def public_diary_page(
        self,
        session: AsyncSession,
        username: str,
        page: int,
        limit: int,
    ) -> tuple[list[DiaryEntry], int] | None:
        user_id = await session.scalar(
            select(User.id).where(
                func.lower(User.username) == username.lower(),
                User.is_active.is_(True),
            )
        )
        if user_id is None:
            return None
        criteria = DiaryEntry.user_id == user_id
        total = await session.scalar(
            select(func.count()).select_from(DiaryEntry).where(criteria)
        )
        rows = await session.scalars(
            select(DiaryEntry)
            .where(criteria)
            .order_by(
                DiaryEntry.watched_at.desc(),
                DiaryEntry.created_at.desc(),
                DiaryEntry.id.desc(),
            )
            .offset((page - 1) * limit)
            .limit(limit)
        )
        return list(rows), total or 0

    async def diary_page(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
        page: int,
        limit: int,
    ) -> tuple[list[DiaryEntry], int]:
        criteria = DiaryEntry.user_id == user_id
        total = await session.scalar(
            select(func.count()).select_from(DiaryEntry).where(criteria)
        )
        rows = await session.scalars(
            select(DiaryEntry)
            .where(criteria)
            .order_by(
                DiaryEntry.watched_at.desc(),
                DiaryEntry.created_at.desc(),
                DiaryEntry.id.desc(),
            )
            .offset((page - 1) * limit)
            .limit(limit)
        )
        return list(rows), total or 0

    async def delete_diary_entry(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
        entry_id: uuid.UUID,
    ) -> bool:
        result = await session.execute(
            delete(DiaryEntry).where(
                DiaryEntry.id == entry_id,
                DiaryEntry.user_id == user_id,
            )
        )
        return bool(result.rowcount)

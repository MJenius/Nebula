import uuid
from datetime import date

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models import DiaryEntry, User, WatchlistEntry
from backend.repositories.application import ApplicationRepository, PublicUserRow
from backend.schemas.application import UserPublic


class ResourceNotFound(Exception):
    pass


class UsernameTaken(Exception):
    pass


class ApplicationService:
    def __init__(self, repository: ApplicationRepository) -> None:
        self.repository = repository

    @staticmethod
    def public_dto(row: PublicUserRow) -> UserPublic:
        user, diary_count, average_rating, follower_count, following_count = row
        return UserPublic(
            id=user.id,
            username=user.username,
            created_at=user.created_at,
            diary_count=diary_count,
            average_rating=(
                float(average_rating) if average_rating is not None else None
            ),
            follower_count=follower_count,
            following_count=following_count,
        )

    async def current_profile(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
    ) -> User:
        user = await self.repository.private_user(session, user_id)
        if user is None:
            raise ResourceNotFound
        return user

    async def update_username(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
        username: str,
    ) -> User:
        user = await self.current_profile(session, user_id)
        existing = await self.repository.user_by_username(session, username)
        if existing and existing.id != user_id:
            raise UsernameTaken

        user.username = username
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            if await self.repository.user_by_username(session, username):
                raise UsernameTaken from None
            raise
        await session.refresh(user)
        return user

    async def public_profile(
        self,
        session: AsyncSession,
        username: str,
    ) -> UserPublic:
        row = await self.repository.public_user(session, username)
        if row is None:
            raise ResourceNotFound
        return self.public_dto(row)

    async def search_users(
        self,
        session: AsyncSession,
        query: str,
        limit: int,
    ) -> list[UserPublic]:
        rows = await self.repository.search_users(session, query.lower(), limit)
        return [self.public_dto(row) for row in rows]

    async def add_watchlist(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
        *,
        movie_id: str,
        title: str | None,
        poster_path: str | None,
        release_year: int | None,
    ) -> WatchlistEntry:
        entry = WatchlistEntry(
            id=uuid.uuid4(),
            user_id=user_id,
            movie_id=movie_id,
            title=title,
            poster_path=poster_path,
            release_year=release_year,
        )
        session.add(entry)
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            existing = await self.repository.watchlist_entry(
                session,
                user_id,
                movie_id,
            )
            if existing is not None:
                return existing
            raise
        await session.refresh(entry)
        return entry

    async def list_watchlist(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
        page: int,
        limit: int,
    ) -> tuple[list[WatchlistEntry], int]:
        return await self.repository.watchlist_page(session, user_id, page, limit)

    async def remove_watchlist(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
        movie_id: str,
    ) -> None:
        await self.repository.delete_watchlist_entry(session, user_id, movie_id)
        await session.commit()

    async def create_diary_entry(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
        *,
        movie_id: str,
        title: str | None,
        poster_path: str | None,
        release_year: int | None,
        rating: float | None,
        review: str | None,
        watched_at: date,
        rewatch: bool,
    ) -> DiaryEntry:
        entry = DiaryEntry(
            id=uuid.uuid4(),
            user_id=user_id,
            movie_id=movie_id,
            title=title,
            poster_path=poster_path,
            release_year=release_year,
            rating=rating,
            review=review,
            watched_at=watched_at,
            is_rewatch=rewatch,
        )
        session.add(entry)
        await session.commit()
        await session.refresh(entry)
        return entry

    async def list_diary(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
        page: int,
        limit: int,
    ) -> tuple[list[DiaryEntry], int]:
        return await self.repository.diary_page(session, user_id, page, limit)

    async def public_diary(
        self,
        session: AsyncSession,
        username: str,
        page: int,
        limit: int,
    ) -> tuple[list[DiaryEntry], int]:
        result = await self.repository.public_diary_page(session, username, page, limit)
        if result is None:
            raise ResourceNotFound
        return result

    async def get_diary_entry(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
        entry_id: uuid.UUID,
    ) -> DiaryEntry:
        entry = await self.repository.diary_entry(session, user_id, entry_id)
        if entry is None:
            raise ResourceNotFound
        return entry

    async def update_diary_entry(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
        entry_id: uuid.UUID,
        changes: dict,
    ) -> DiaryEntry:
        entry = await self.get_diary_entry(session, user_id, entry_id)
        for field, value in changes.items():
            setattr(entry, "is_rewatch" if field == "rewatch" else field, value)
        await session.commit()
        await session.refresh(entry)
        return entry

    async def delete_diary_entry(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
        entry_id: uuid.UUID,
    ) -> None:
        deleted = await self.repository.delete_diary_entry(
            session,
            user_id,
            entry_id,
        )
        if not deleted:
            raise ResourceNotFound
        await session.commit()

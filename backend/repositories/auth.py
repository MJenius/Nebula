import uuid
from datetime import datetime

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models import RefreshSession, User


class AuthRepository:
    @staticmethod
    async def user_by_email(session: AsyncSession, email: str) -> User | None:
        return await session.scalar(
            select(User).where(func.lower(User.email) == email.lower())
        )

    @staticmethod
    async def user_by_username(session: AsyncSession, username: str) -> User | None:
        return await session.scalar(
            select(User).where(func.lower(User.username) == username.lower())
        )

    @staticmethod
    async def user_by_identifier(
        session: AsyncSession,
        identifier: str,
    ) -> User | None:
        normalized = identifier.lower()
        return await session.scalar(
            select(User).where(
                or_(
                    func.lower(User.email) == normalized,
                    func.lower(User.username) == normalized,
                )
            )
        )

    @staticmethod
    async def user_by_id(session: AsyncSession, user_id: uuid.UUID) -> User | None:
        return await session.get(User, user_id)

    @staticmethod
    async def refresh_session_for_update(
        session: AsyncSession,
        token_hash: str,
    ) -> RefreshSession | None:
        return await session.scalar(
            select(RefreshSession)
            .where(RefreshSession.token_hash == token_hash)
            .with_for_update()
        )

    @staticmethod
    async def revoke_family(
        session: AsyncSession,
        family_id: uuid.UUID,
        revoked_at: datetime,
    ) -> None:
        await session.execute(
            update(RefreshSession)
            .where(
                RefreshSession.family_id == family_id,
                RefreshSession.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at)
        )

    @staticmethod
    async def revoke_user_sessions(
        session: AsyncSession,
        user_id: uuid.UUID,
        revoked_at: datetime,
    ) -> None:
        await session.execute(
            update(RefreshSession)
            .where(
                RefreshSession.user_id == user_id,
                RefreshSession.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at)
        )

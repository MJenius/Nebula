import asyncio
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models import RefreshSession, User
from backend.repositories.auth import AuthRepository
from backend.security import InvalidAccessToken, PasswordService, TokenService


logger = logging.getLogger(__name__)


class DuplicateEmail(Exception):
    pass


class DuplicateUsername(Exception):
    pass


class InvalidCredentials(Exception):
    pass


class InvalidRefreshToken(Exception):
    pass


class RefreshTokenReuse(Exception):
    pass


@dataclass(frozen=True)
class AuthTokens:
    user: User
    access_token: str
    access_expires_at: datetime
    refresh_token: str
    refresh_expires_at: datetime


class AuthService:
    def __init__(
        self,
        repository: AuthRepository,
        passwords: PasswordService,
        tokens: TokenService,
    ) -> None:
        self.repository = repository
        self.passwords = passwords
        self.tokens = tokens

    async def register(
        self,
        session: AsyncSession,
        *,
        email: str,
        username: str,
        password: str,
    ) -> User:
        if await self.repository.user_by_email(session, email):
            raise DuplicateEmail
        if await self.repository.user_by_username(session, username):
            raise DuplicateUsername

        password_hash = await asyncio.to_thread(self.passwords.hash_password, password)
        user = User(
            id=uuid.uuid4(),
            email=email.lower(),
            username=username.lower(),
            password_hash=password_hash,
        )
        session.add(user)
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            if await self.repository.user_by_email(session, email):
                raise DuplicateEmail from None
            if await self.repository.user_by_username(session, username):
                raise DuplicateUsername from None
            raise
        await session.refresh(user)
        return user

    async def login(
        self,
        session: AsyncSession,
        *,
        identifier: str,
        password: str,
    ) -> AuthTokens:
        user = await self.repository.user_by_identifier(session, identifier)
        password_hash = user.password_hash if user else self.passwords.dummy_hash
        valid = await asyncio.to_thread(
            self.passwords.verify_password,
            password,
            password_hash,
        )
        if not user or not valid or not user.is_active:
            logger.info("Authentication login rejected")
            raise InvalidCredentials

        if self.passwords.needs_rehash(user.password_hash):
            user.password_hash = await asyncio.to_thread(
                self.passwords.hash_password,
                password,
            )

        now = datetime.now(timezone.utc)
        raw_refresh = self.tokens.create_refresh_token()
        refresh_expires = now + self.tokens.refresh_ttl
        session.add(
            RefreshSession(
                id=uuid.uuid4(),
                user_id=user.id,
                token_hash=self.tokens.hash_refresh_token(raw_refresh),
                family_id=uuid.uuid4(),
                expires_at=refresh_expires,
            )
        )
        await session.commit()
        access, access_expires = self.tokens.create_access_token(user.id, now=now)
        logger.info("Authentication login succeeded user_id=%s", user.id)
        return AuthTokens(
            user=user,
            access_token=access,
            access_expires_at=access_expires,
            refresh_token=raw_refresh,
            refresh_expires_at=refresh_expires,
        )

    async def authenticate_access(
        self,
        session: AsyncSession,
        token: str,
    ) -> User:
        try:
            user_id = self.tokens.verify_access_token(token)
        except InvalidAccessToken:
            raise InvalidCredentials from None
        user = await self.repository.user_by_id(session, user_id)
        if not user or not user.is_active:
            raise InvalidCredentials
        return user

    async def refresh(
        self,
        session: AsyncSession,
        raw_token: str,
    ) -> AuthTokens:
        now = datetime.now(timezone.utc)
        stored = await self.repository.refresh_session_for_update(
            session,
            self.tokens.hash_refresh_token(raw_token),
        )
        if stored is None:
            raise InvalidRefreshToken

        if stored.revoked_at is not None:
            if stored.replaced_by_id is not None:
                await self.repository.revoke_family(session, stored.family_id, now)
                await session.commit()
                logger.warning(
                    "Refresh-token reuse detected user_id=%s family_id=%s",
                    stored.user_id,
                    stored.family_id,
                )
                raise RefreshTokenReuse
            raise InvalidRefreshToken

        if stored.expires_at <= now:
            stored.revoked_at = now
            await session.commit()
            raise InvalidRefreshToken

        user = await self.repository.user_by_id(session, stored.user_id)
        if not user or not user.is_active:
            stored.revoked_at = now
            await session.commit()
            raise InvalidRefreshToken

        replacement_id = uuid.uuid4()
        raw_replacement = self.tokens.create_refresh_token()
        session.add(
            RefreshSession(
                id=replacement_id,
                user_id=stored.user_id,
                token_hash=self.tokens.hash_refresh_token(raw_replacement),
                family_id=stored.family_id,
                expires_at=stored.expires_at,
            )
        )
        await session.flush()
        stored.revoked_at = now
        stored.replaced_by_id = replacement_id
        await session.commit()

        access, access_expires = self.tokens.create_access_token(user.id, now=now)
        logger.info("Authentication refresh succeeded user_id=%s", user.id)
        return AuthTokens(
            user=user,
            access_token=access,
            access_expires_at=access_expires,
            refresh_token=raw_replacement,
            refresh_expires_at=stored.expires_at,
        )

    async def logout(self, session: AsyncSession, raw_token: str) -> None:
        stored = await self.repository.refresh_session_for_update(
            session,
            self.tokens.hash_refresh_token(raw_token),
        )
        if stored and stored.revoked_at is None:
            stored.revoked_at = datetime.now(timezone.utc)
            await session.commit()
            logger.info("Authentication logout user_id=%s", stored.user_id)

    async def logout_all(self, session: AsyncSession, user_id: uuid.UUID) -> None:
        await self.repository.revoke_user_sessions(
            session,
            user_id,
            datetime.now(timezone.utc),
        )
        await session.commit()
        logger.info("Authentication logout-all user_id=%s", user_id)

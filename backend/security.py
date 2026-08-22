import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
import jwt
from jwt import InvalidTokenError

from backend.config import Settings


class InvalidAccessToken(Exception):
    pass


class PasswordService:
    def __init__(self) -> None:
        self._hasher = PasswordHasher()
        self.dummy_hash = self._hasher.hash(secrets.token_urlsafe(32))

    def hash_password(self, password: str) -> str:
        return self._hasher.hash(password)

    def verify_password(self, password: str, password_hash: str) -> bool:
        try:
            return self._hasher.verify(password_hash, password)
        except (VerificationError, InvalidHashError):
            return False

    def needs_rehash(self, password_hash: str) -> bool:
        try:
            return self._hasher.check_needs_rehash(password_hash)
        except InvalidHashError:
            return False


class TokenService:
    def __init__(self, settings: Settings) -> None:
        if not settings.jwt_secret or len(settings.jwt_secret) < 32:
            raise ValueError("JWT_SECRET must contain at least 32 characters")
        if settings.jwt_algorithm != "HS256":
            raise ValueError("Only JWT_ALGORITHM=HS256 is supported")
        if settings.access_token_ttl_minutes <= 0:
            raise ValueError("ACCESS_TOKEN_TTL_MINUTES must be positive")
        if settings.refresh_token_ttl_days <= 0:
            raise ValueError("REFRESH_TOKEN_TTL_DAYS must be positive")

        self.secret = settings.jwt_secret
        self.algorithm = settings.jwt_algorithm
        self.issuer = settings.jwt_issuer
        self.audience = settings.jwt_audience
        self.access_ttl = timedelta(minutes=settings.access_token_ttl_minutes)
        self.refresh_ttl = timedelta(days=settings.refresh_token_ttl_days)

    def create_access_token(
        self,
        user_id: uuid.UUID,
        *,
        now: datetime | None = None,
    ) -> tuple[str, datetime]:
        issued_at = now or datetime.now(timezone.utc)
        expires_at = issued_at + self.access_ttl
        token = jwt.encode(
            {
                "sub": str(user_id),
                "iat": issued_at,
                "exp": expires_at,
                "iss": self.issuer,
                "aud": self.audience,
                "jti": str(uuid.uuid4()),
            },
            self.secret,
            algorithm=self.algorithm,
        )
        return token, expires_at

    def verify_access_token(self, token: str) -> uuid.UUID:
        try:
            claims = jwt.decode(
                token,
                self.secret,
                algorithms=[self.algorithm],
                issuer=self.issuer,
                audience=self.audience,
                options={"require": ["sub", "iat", "exp", "iss", "aud", "jti"]},
            )
            return uuid.UUID(claims["sub"])
        except (InvalidTokenError, KeyError, TypeError, ValueError) as exc:
            raise InvalidAccessToken from exc

    @staticmethod
    def create_refresh_token() -> str:
        return secrets.token_urlsafe(48)

    @staticmethod
    def hash_refresh_token(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

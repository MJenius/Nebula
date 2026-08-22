import os
from dataclasses import dataclass

from dotenv import load_dotenv


DEFAULT_CORS_ORIGINS = (
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3001",
)


@dataclass(frozen=True)
class Settings:
    database_url: str | None = None
    database_pool_size: int = 5
    database_max_overflow: int = 10
    database_pool_timeout: int = 30
    database_pool_recycle: int = 1800
    jwt_secret: str | None = None
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = "nebula-api"
    jwt_audience: str = "nebula-web"
    access_token_ttl_minutes: int = 15
    refresh_token_ttl_days: int = 30
    refresh_cookie_name: str = "nebula_refresh"
    refresh_cookie_secure: bool = False
    refresh_cookie_samesite: str = "lax"
    pinecone_api_key: str | None = None
    pinecone_index_name: str = "nebula-index"
    embedding_model_name: str = "all-MiniLM-L6-v2"
    embedding_dimension: int = 384
    redis_url: str = "redis://localhost:6379/0"
    cache_schema_version: str = "v1"
    catalog_version: str = "v1"
    search_algorithm_version: str = "v1"
    search_cache_ttl: int = 900
    similar_cache_ttl: int = 3600
    catalog_cache_ttl: int = 21600
    semantic_rate_limit: int = 30
    semantic_rate_limit_window: int = 60
    auth_login_rate_limit: int = 10
    auth_login_rate_limit_window: int = 300
    auth_register_rate_limit: int = 5
    auth_register_rate_limit_window: int = 3600
    auth_refresh_rate_limit: int = 30
    auth_refresh_rate_limit_window: int = 60
    social_mutation_rate_limit: int = 30
    social_mutation_rate_limit_window: int = 60
    cors_origins: tuple[str, ...] = DEFAULT_CORS_ORIGINS
    testing: bool = False

    def validate_runtime(self) -> None:
        positive = {
            "EMBEDDING_DIMENSION": self.embedding_dimension,
            "SEARCH_CACHE_TTL": self.search_cache_ttl,
            "SIMILAR_CACHE_TTL": self.similar_cache_ttl,
            "CATALOG_CACHE_TTL": self.catalog_cache_ttl,
            "SEMANTIC_RATE_LIMIT": self.semantic_rate_limit,
            "AUTH_LOGIN_RATE_LIMIT": self.auth_login_rate_limit,
            "AUTH_REGISTER_RATE_LIMIT": self.auth_register_rate_limit,
            "AUTH_REFRESH_RATE_LIMIT": self.auth_refresh_rate_limit,
            "SOCIAL_MUTATION_RATE_LIMIT": self.social_mutation_rate_limit,
        }
        invalid = [name for name, value in positive.items() if value <= 0]
        if invalid:
            raise RuntimeError(
                "Configuration values must be positive: " + ", ".join(invalid)
            )
        if self.database_url and (not self.jwt_secret or len(self.jwt_secret) < 32):
            raise RuntimeError("JWT_SECRET must contain at least 32 characters")
        if not self.redis_url.startswith(("redis://", "rediss://")):
            raise RuntimeError("REDIS_URL must use redis:// or rediss://")

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        origins = os.getenv("CORS_ORIGINS")
        catalog_version = os.getenv("CATALOG_VERSION")
        return cls(
            pinecone_api_key=os.getenv("PINECONE_API_KEY") or None,
            database_url=os.getenv("DATABASE_URL") or None,
            database_pool_size=int(os.getenv("DATABASE_POOL_SIZE") or "5"),
            database_max_overflow=int(os.getenv("DATABASE_MAX_OVERFLOW") or "10"),
            database_pool_timeout=int(os.getenv("DATABASE_POOL_TIMEOUT") or "30"),
            database_pool_recycle=int(os.getenv("DATABASE_POOL_RECYCLE") or "1800"),
            jwt_secret=os.getenv("JWT_SECRET") or None,
            jwt_algorithm=os.getenv("JWT_ALGORITHM") or "HS256",
            jwt_issuer=os.getenv("JWT_ISSUER") or "nebula-api",
            jwt_audience=os.getenv("JWT_AUDIENCE") or "nebula-web",
            access_token_ttl_minutes=int(os.getenv("ACCESS_TOKEN_TTL_MINUTES") or "15"),
            refresh_token_ttl_days=int(os.getenv("REFRESH_TOKEN_TTL_DAYS") or "30"),
            refresh_cookie_name=os.getenv("REFRESH_COOKIE_NAME") or "nebula_refresh",
            refresh_cookie_secure=(
                (os.getenv("REFRESH_COOKIE_SECURE") or "false").lower() == "true"
            ),
            refresh_cookie_samesite=(
                os.getenv("REFRESH_COOKIE_SAMESITE") or "lax"
            ).lower(),
            pinecone_index_name=os.getenv("PINECONE_INDEX_NAME") or "nebula-index",
            embedding_model_name=(
                os.getenv("EMBEDDING_MODEL_NAME") or "all-MiniLM-L6-v2"
            ),
            embedding_dimension=int(os.getenv("EMBEDDING_DIMENSION") or "384"),
            redis_url=os.getenv("REDIS_URL") or "redis://localhost:6379/0",
            cache_schema_version=os.getenv("CACHE_SCHEMA_VERSION") or "v1",
            catalog_version=(
                "" if catalog_version == "default" else catalog_version or "v1"
            ),
            search_algorithm_version=(os.getenv("SEARCH_ALGORITHM_VERSION") or "v1"),
            search_cache_ttl=int(os.getenv("SEARCH_CACHE_TTL") or "900"),
            similar_cache_ttl=int(os.getenv("SIMILAR_CACHE_TTL") or "3600"),
            catalog_cache_ttl=int(os.getenv("CATALOG_CACHE_TTL") or "21600"),
            semantic_rate_limit=int(os.getenv("SEMANTIC_RATE_LIMIT") or "30"),
            semantic_rate_limit_window=int(
                os.getenv("SEMANTIC_RATE_LIMIT_WINDOW") or "60"
            ),
            auth_login_rate_limit=int(os.getenv("AUTH_LOGIN_RATE_LIMIT") or "10"),
            auth_login_rate_limit_window=int(
                os.getenv("AUTH_LOGIN_RATE_LIMIT_WINDOW") or "300"
            ),
            auth_register_rate_limit=int(os.getenv("AUTH_REGISTER_RATE_LIMIT") or "5"),
            auth_register_rate_limit_window=int(
                os.getenv("AUTH_REGISTER_RATE_LIMIT_WINDOW") or "3600"
            ),
            auth_refresh_rate_limit=int(os.getenv("AUTH_REFRESH_RATE_LIMIT") or "30"),
            auth_refresh_rate_limit_window=int(
                os.getenv("AUTH_REFRESH_RATE_LIMIT_WINDOW") or "60"
            ),
            social_mutation_rate_limit=int(
                os.getenv("SOCIAL_MUTATION_RATE_LIMIT") or "30"
            ),
            social_mutation_rate_limit_window=int(
                os.getenv("SOCIAL_MUTATION_RATE_LIMIT_WINDOW") or "60"
            ),
            cors_origins=(
                tuple(origin.strip() for origin in origins.split(",") if origin.strip())
                if origins
                else DEFAULT_CORS_ORIGINS
            ),
            testing=(os.getenv("TESTING") or "").lower() == "true",
        )

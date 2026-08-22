from backend.config import Settings
from backend.database import create_database
from backend.models import Base


def test_database_is_optional_for_semantic_only_runtime():
    assert create_database(Settings(database_url=None, testing=True)) is None


def test_model_metadata_contains_only_transactional_application_tables():
    assert set(Base.metadata.tables) == {
        "users",
        "refresh_sessions",
        "watchlists",
        "diary_entries",
        "follows",
        "friend_requests",
        "notifications",
    }
    assert "movies" not in Base.metadata.tables
    assert "movie_metadata" not in Base.metadata.tables


def test_database_pool_settings_load_from_environment(monkeypatch):
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+asyncpg://example.invalid/nebula",
    )
    monkeypatch.setenv("DATABASE_POOL_SIZE", "7")
    monkeypatch.setenv("DATABASE_MAX_OVERFLOW", "3")
    monkeypatch.setenv("DATABASE_POOL_TIMEOUT", "12")
    monkeypatch.setenv("DATABASE_POOL_RECYCLE", "600")

    settings = Settings.from_env()

    assert settings.database_url.endswith("/nebula")
    assert settings.database_pool_size == 7
    assert settings.database_max_overflow == 3
    assert settings.database_pool_timeout == 12
    assert settings.database_pool_recycle == 600


def test_default_pinecone_namespace_loads_from_environment(monkeypatch):
    monkeypatch.setenv("CATALOG_VERSION", "default")

    assert Settings.from_env().catalog_version == ""

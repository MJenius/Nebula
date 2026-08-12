from backend.api.application import diary_router, users_router, watchlist_router
from backend.api.auth import router as auth_router
from backend.api.engine import router as engine_router
from backend.api.health import router as health_router
from backend.api.search import router as search_router
from backend.api.social import notifications_router, social_router

__all__ = [
    "auth_router",
    "diary_router",
    "engine_router",
    "notifications_router",
    "social_router",
    "health_router",
    "search_router",
    "users_router",
    "watchlist_router",
]

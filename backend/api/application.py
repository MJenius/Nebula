import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db_session
from backend.dependencies import get_current_user
from backend.repositories.application import ApplicationRepository
from backend.schemas.application import (
    DiaryCreate,
    DiaryItem,
    DiaryPage,
    DiaryUpdate,
    MovieSnapshot,
    UserPrivate,
    UserPublic,
    UserSearchResponse,
    UserUpdate,
    WatchlistItem,
    WatchlistPage,
)
from backend.schemas.auth import AuthenticatedUser
from backend.services.application import (
    ApplicationService,
    ResourceNotFound,
    UsernameTaken,
)


users_router = APIRouter(prefix="/api/users", tags=["users"])
watchlist_router = APIRouter(prefix="/api/watchlist", tags=["watchlist"])
diary_router = APIRouter(prefix="/api/diary", tags=["diary"])
Session = Annotated[AsyncSession, Depends(get_db_session)]
CurrentUser = Annotated[AuthenticatedUser, Depends(get_current_user)]
Page = Annotated[int, Query(ge=1)]
Limit = Annotated[int, Query(ge=1, le=100)]
MoviePath = Annotated[
    str,
    Path(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9:_-]+$"),
]
service = ApplicationService(ApplicationRepository())


@users_router.get("/me", response_model=UserPrivate)
async def current_profile(
    current_user: CurrentUser,
    session: Session,
) -> UserPrivate:
    try:
        user = await service.current_profile(session, current_user.id)
    except ResourceNotFound:
        raise HTTPException(status_code=404, detail="User not found") from None
    return UserPrivate.model_validate(user)


@users_router.patch("/me", response_model=UserPrivate)
async def update_profile(
    payload: UserUpdate,
    current_user: CurrentUser,
    session: Session,
) -> UserPrivate:
    try:
        user = await service.update_username(
            session,
            current_user.id,
            payload.username,
        )
    except UsernameTaken:
        raise HTTPException(
            status_code=409, detail="Username is already registered"
        ) from None
    return UserPrivate.model_validate(user)


@users_router.get("/search", response_model=UserSearchResponse)
async def search_users(
    session: Session,
    q: Annotated[
        str,
        Query(min_length=2, max_length=30, pattern=r"^[A-Za-z0-9_]+$"),
    ],
    limit: Annotated[int, Query(ge=1, le=25)] = 10,
) -> UserSearchResponse:
    items = await service.search_users(session, q.lower(), limit)
    return UserSearchResponse(items=items)


@users_router.get("/{username}", response_model=UserPublic)
async def public_profile(
    username: Annotated[
        str,
        Path(min_length=3, max_length=30, pattern=r"^[A-Za-z0-9_]+$"),
    ],
    session: Session,
) -> UserPublic:
    try:
        return await service.public_profile(session, username)
    except ResourceNotFound:
        raise HTTPException(status_code=404, detail="User not found") from None


@users_router.get("/{username}/diary", response_model=DiaryPage)
async def public_diary(
    username: Annotated[
        str,
        Path(min_length=3, max_length=30, pattern=r"^[A-Za-z0-9_]+$"),
    ],
    session: Session,
    page: Page = 1,
    limit: Limit = 20,
) -> DiaryPage:
    try:
        items, total = await service.public_diary(session, username, page, limit)
    except ResourceNotFound:
        raise HTTPException(status_code=404, detail="User not found") from None
    return DiaryPage(
        items=[DiaryItem.model_validate(item) for item in items],
        page=page,
        limit=limit,
        total=total,
    )


@watchlist_router.get("", response_model=WatchlistPage)
async def list_watchlist(
    current_user: CurrentUser,
    session: Session,
    page: Page = 1,
    limit: Limit = 50,
) -> WatchlistPage:
    items, total = await service.list_watchlist(
        session,
        current_user.id,
        page,
        limit,
    )
    return WatchlistPage(items=items, page=page, limit=limit, total=total)


@watchlist_router.post("", response_model=WatchlistItem)
async def add_watchlist(
    payload: MovieSnapshot,
    current_user: CurrentUser,
    session: Session,
) -> WatchlistItem:
    entry = await service.add_watchlist(
        session,
        current_user.id,
        **payload.model_dump(),
    )
    return WatchlistItem.model_validate(entry)


@watchlist_router.delete("/{movie_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_watchlist(
    movie_id: MoviePath,
    current_user: CurrentUser,
    session: Session,
) -> Response:
    await service.remove_watchlist(session, current_user.id, movie_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@diary_router.get("", response_model=DiaryPage)
async def list_diary(
    current_user: CurrentUser,
    session: Session,
    page: Page = 1,
    limit: Limit = 20,
) -> DiaryPage:
    items, total = await service.list_diary(
        session,
        current_user.id,
        page,
        limit,
    )
    return DiaryPage(
        items=[DiaryItem.model_validate(item) for item in items],
        page=page,
        limit=limit,
        total=total,
    )


@diary_router.post("", response_model=DiaryItem, status_code=status.HTTP_201_CREATED)
async def create_diary_entry(
    payload: DiaryCreate,
    current_user: CurrentUser,
    session: Session,
) -> DiaryItem:
    entry = await service.create_diary_entry(
        session,
        current_user.id,
        **payload.model_dump(),
    )
    return DiaryItem.model_validate(entry)


@diary_router.get("/{entry_id}", response_model=DiaryItem)
async def get_diary_entry(
    entry_id: uuid.UUID,
    current_user: CurrentUser,
    session: Session,
) -> DiaryItem:
    try:
        entry = await service.get_diary_entry(
            session,
            current_user.id,
            entry_id,
        )
    except ResourceNotFound:
        raise HTTPException(status_code=404, detail="Diary entry not found") from None
    return DiaryItem.model_validate(entry)


@diary_router.patch("/{entry_id}", response_model=DiaryItem)
async def update_diary_entry(
    entry_id: uuid.UUID,
    payload: DiaryUpdate,
    current_user: CurrentUser,
    session: Session,
) -> DiaryItem:
    try:
        entry = await service.update_diary_entry(
            session,
            current_user.id,
            entry_id,
            payload.model_dump(exclude_unset=True),
        )
    except ResourceNotFound:
        raise HTTPException(status_code=404, detail="Diary entry not found") from None
    return DiaryItem.model_validate(entry)


@diary_router.delete("/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_diary_entry(
    entry_id: uuid.UUID,
    current_user: CurrentUser,
    session: Session,
) -> Response:
    try:
        await service.delete_diary_entry(
            session,
            current_user.id,
            entry_id,
        )
    except ResourceNotFound:
        raise HTTPException(status_code=404, detail="Diary entry not found") from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)

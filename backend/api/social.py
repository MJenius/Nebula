import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db_session
from backend.dependencies import (
    client_ip,
    enforce_rate_limit,
    get_cache_repository,
    get_current_user,
)
from backend.repositories.cache import CacheRepository
from backend.repositories.social import SocialRepository
from backend.schemas.auth import AuthenticatedUser, MessageResponse
from backend.schemas.social import (
    FollowState,
    FriendRequestItem,
    NotificationItem,
    NotificationPage,
    RelationshipState,
    UnreadCount,
)
from backend.services.social import (
    FriendRequestConflict,
    InvalidSocialAction,
    InvalidTransition,
    SocialNotFound,
    SocialService,
)


social_router = APIRouter(prefix="/api", tags=["social"])
notifications_router = APIRouter(prefix="/api/notifications", tags=["notifications"])
Session = Annotated[AsyncSession, Depends(get_db_session)]
CurrentUser = Annotated[AuthenticatedUser, Depends(get_current_user)]
Cache = Annotated[CacheRepository | None, Depends(get_cache_repository)]
service = SocialService(SocialRepository())


def social_error(error: Exception) -> HTTPException:
    if isinstance(error, SocialNotFound):
        return HTTPException(status_code=404, detail="Resource not found")
    if isinstance(error, InvalidSocialAction):
        return HTTPException(status_code=400, detail="You cannot target yourself")
    if isinstance(error, FriendRequestConflict):
        return HTTPException(
            status_code=409,
            detail="A pending friend request exists in the other direction",
        )
    return HTTPException(status_code=409, detail="Friend request is no longer pending")


@social_router.post("/users/{user_id}/follow", response_model=FollowState)
async def follow_user(
    user_id: uuid.UUID,
    current_user: CurrentUser,
    session: Session,
    request: Request,
    cache: Cache,
) -> FollowState:
    settings = request.app.state.settings
    await enforce_rate_limit(
        request,
        cache,
        scope="social-mutation",
        identity=f"{current_user.id}:{client_ip(request)}",
        limit=settings.social_mutation_rate_limit,
        window=settings.social_mutation_rate_limit_window,
    )

    try:
        return await service.follow(
            session, current_user.id, current_user.username, user_id
        )
    except (SocialNotFound, InvalidSocialAction) as error:
        raise social_error(error) from None


@social_router.delete("/users/{user_id}/follow", response_model=FollowState)
async def unfollow_user(
    user_id: uuid.UUID, current_user: CurrentUser, session: Session
) -> FollowState:
    try:
        return await service.unfollow(session, current_user.id, user_id)
    except (SocialNotFound, InvalidSocialAction) as error:
        raise social_error(error) from None


@social_router.get("/users/{user_id}/relationship", response_model=RelationshipState)
async def relationship(
    user_id: uuid.UUID, current_user: CurrentUser, session: Session
) -> RelationshipState:
    try:
        return await service.relationship(session, current_user.id, user_id)
    except (SocialNotFound, InvalidSocialAction) as error:
        raise social_error(error) from None


@social_router.post(
    "/users/{user_id}/friend-requests", response_model=FriendRequestItem
)
async def send_friend_request(
    user_id: uuid.UUID,
    current_user: CurrentUser,
    session: Session,
    request: Request,
    cache: Cache,
) -> FriendRequestItem:
    settings = request.app.state.settings
    await enforce_rate_limit(
        request,
        cache,
        scope="social-mutation",
        identity=f"{current_user.id}:{client_ip(request)}",
        limit=settings.social_mutation_rate_limit,
        window=settings.social_mutation_rate_limit_window,
    )

    try:
        friend_request = await service.send_friend_request(
            session, current_user.id, current_user.username, user_id
        )
    except (SocialNotFound, InvalidSocialAction, FriendRequestConflict) as error:
        raise social_error(error) from None
    return FriendRequestItem.model_validate(friend_request)


async def transition(
    request_id: uuid.UUID,
    action: str,
    current_user: AuthenticatedUser,
    session: AsyncSession,
) -> FriendRequestItem:
    try:
        request = await service.transition_friend_request(
            session, current_user.id, request_id, action
        )
    except (SocialNotFound, InvalidTransition) as error:
        raise social_error(error) from None
    return FriendRequestItem.model_validate(request)


@social_router.post(
    "/friend-requests/{request_id}/accept", response_model=FriendRequestItem
)
async def accept_friend_request(
    request_id: uuid.UUID, current_user: CurrentUser, session: Session
) -> FriendRequestItem:
    return await transition(request_id, "accept", current_user, session)


@social_router.post(
    "/friend-requests/{request_id}/reject", response_model=FriendRequestItem
)
async def reject_friend_request(
    request_id: uuid.UUID, current_user: CurrentUser, session: Session
) -> FriendRequestItem:
    return await transition(request_id, "reject", current_user, session)


@social_router.post(
    "/friend-requests/{request_id}/cancel", response_model=FriendRequestItem
)
async def cancel_friend_request(
    request_id: uuid.UUID, current_user: CurrentUser, session: Session
) -> FriendRequestItem:
    return await transition(request_id, "cancel", current_user, session)


@notifications_router.get("", response_model=NotificationPage)
async def list_notifications(
    current_user: CurrentUser,
    session: Session,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
) -> NotificationPage:
    items, total = await service.list_notifications(
        session, current_user.id, page, limit
    )
    return NotificationPage(items=items, page=page, limit=limit, total=total)


@notifications_router.get("/unread-count", response_model=UnreadCount)
async def unread_count(current_user: CurrentUser, session: Session) -> UnreadCount:
    return UnreadCount(
        unread_count=await service.unread_count(session, current_user.id)
    )


@notifications_router.post("/read-all", response_model=MessageResponse)
async def mark_all_read(current_user: CurrentUser, session: Session) -> MessageResponse:
    await service.mark_all_read(session, current_user.id)
    return MessageResponse(message="Notifications marked as read")


@notifications_router.get("/{notification_id}", response_model=NotificationItem)
async def get_notification(
    notification_id: uuid.UUID, current_user: CurrentUser, session: Session
) -> NotificationItem:
    try:
        return await service.get_notification(session, current_user.id, notification_id)
    except SocialNotFound as error:
        raise social_error(error) from None


@notifications_router.patch("/{notification_id}/read", response_model=NotificationItem)
async def mark_notification_read(
    notification_id: uuid.UUID, current_user: CurrentUser, session: Session
) -> NotificationItem:
    try:
        return await service.mark_notification_read(
            session, current_user.id, notification_id
        )
    except SocialNotFound as error:
        raise social_error(error) from None


@notifications_router.delete(
    "/{notification_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_notification(
    notification_id: uuid.UUID, current_user: CurrentUser, session: Session
) -> Response:
    try:
        await service.delete_notification(session, current_user.id, notification_id)
    except SocialNotFound as error:
        raise social_error(error) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)

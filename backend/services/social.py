import uuid
from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models import Follow, FriendRequest, Notification
from backend.repositories.social import NotificationRow, SocialRepository
from backend.schemas.social import (
    FollowState,
    NotificationItem,
    NotificationType,
    RelationshipState,
)


class SocialNotFound(Exception):
    pass


class InvalidSocialAction(Exception):
    pass


class FriendRequestConflict(Exception):
    pass


class InvalidTransition(Exception):
    pass


class SocialService:
    def __init__(self, repository: SocialRepository) -> None:
        self.repository = repository

    async def _target(
        self,
        session: AsyncSession,
        current_user_id: uuid.UUID,
        target_user_id: uuid.UUID,
    ) -> None:
        if current_user_id == target_user_id:
            raise InvalidSocialAction
        if await self.repository.active_user(session, target_user_id) is None:
            raise SocialNotFound

    async def _follow_state(
        self,
        session: AsyncSession,
        current_user_id: uuid.UUID,
        target_user_id: uuid.UUID,
    ) -> FollowState:
        follower_count, following_count = await self.repository.follow_counts(
            session, target_user_id
        )
        return FollowState(
            target_user_id=target_user_id,
            is_following=await self.repository.follows(
                session, current_user_id, target_user_id
            ),
            follower_count=follower_count,
            following_count=following_count,
        )

    async def follow(
        self,
        session: AsyncSession,
        current_user_id: uuid.UUID,
        current_username: str,
        target_user_id: uuid.UUID,
    ) -> FollowState:
        await self._target(session, current_user_id, target_user_id)
        if await self.repository.follows(session, current_user_id, target_user_id):
            return await self._follow_state(session, current_user_id, target_user_id)
        session.add(Follow(follower_id=current_user_id, following_id=target_user_id))
        session.add(
            Notification(
                user_id=target_user_id,
                actor_id=current_user_id,
                type=NotificationType.FOLLOW.value,
                payload={"username_snapshot": current_username},
            )
        )
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            if await self.repository.follows(session, current_user_id, target_user_id):
                return await self._follow_state(
                    session, current_user_id, target_user_id
                )
            raise
        return await self._follow_state(session, current_user_id, target_user_id)

    async def unfollow(
        self,
        session: AsyncSession,
        current_user_id: uuid.UUID,
        target_user_id: uuid.UUID,
    ) -> FollowState:
        await self._target(session, current_user_id, target_user_id)
        await self.repository.remove_follow(session, current_user_id, target_user_id)
        await session.commit()
        return await self._follow_state(session, current_user_id, target_user_id)

    async def relationship(
        self,
        session: AsyncSession,
        current_user_id: uuid.UUID,
        target_user_id: uuid.UUID,
    ) -> RelationshipState:
        await self._target(session, current_user_id, target_user_id)
        state = await self._follow_state(session, current_user_id, target_user_id)
        request = await self.repository.relationship_request(
            session, current_user_id, target_user_id
        )
        return RelationshipState(
            **state.model_dump(),
            friend_request_id=request.id if request else None,
            direction=(
                "outgoing"
                if request and request.sender_id == current_user_id
                else "incoming" if request else None
            ),
            status=request.status if request else None,
        )

    async def send_friend_request(
        self,
        session: AsyncSession,
        current_user_id: uuid.UUID,
        current_username: str,
        target_user_id: uuid.UUID,
    ) -> FriendRequest:
        await self._target(session, current_user_id, target_user_id)
        pending = await self.repository.pending_between(
            session, current_user_id, target_user_id
        )
        if pending:
            if pending.sender_id == current_user_id:
                return pending
            raise FriendRequestConflict
        request = FriendRequest(
            id=uuid.uuid4(),
            sender_id=current_user_id,
            receiver_id=target_user_id,
        )
        session.add(request)
        session.add(
            Notification(
                user_id=target_user_id,
                actor_id=current_user_id,
                type=NotificationType.FRIEND_REQUEST_RECEIVED.value,
                payload={
                    "friend_request_id": str(request.id),
                    "username_snapshot": current_username,
                },
            )
        )
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            pending = await self.repository.pending_between(
                session, current_user_id, target_user_id
            )
            if pending and pending.sender_id == current_user_id:
                return pending
            if pending:
                raise FriendRequestConflict from None
            raise
        await session.refresh(request)
        return request

    async def transition_friend_request(
        self,
        session: AsyncSession,
        current_user_id: uuid.UUID,
        request_id: uuid.UUID,
        action: str,
    ) -> FriendRequest:
        request = await self.repository.friend_request_for_update(session, request_id)
        if request is None:
            raise SocialNotFound
        authorized = (
            current_user_id == request.receiver_id
            if action in {"accept", "reject"}
            else current_user_id == request.sender_id
        )
        if not authorized:
            raise SocialNotFound
        if request.status != "pending":
            raise InvalidTransition
        request.status = {
            "accept": "accepted",
            "reject": "rejected",
            "cancel": "cancelled",
        }[action]
        await session.commit()
        await session.refresh(request)
        return request

    @staticmethod
    def notification_dto(row: NotificationRow) -> NotificationItem:
        notification, actor_username = row
        return NotificationItem(
            id=notification.id,
            actor_id=notification.actor_id,
            actor_username=actor_username,
            type=notification.type,
            payload=notification.payload,
            read_at=notification.read_at,
            created_at=notification.created_at,
        )

    async def list_notifications(
        self, session: AsyncSession, user_id: uuid.UUID, page: int, limit: int
    ) -> tuple[list[NotificationItem], int]:
        rows, total = await self.repository.notifications(session, user_id, page, limit)
        return [self.notification_dto(row) for row in rows], total

    async def get_notification(
        self, session: AsyncSession, user_id: uuid.UUID, notification_id: uuid.UUID
    ) -> NotificationItem:
        row = await self.repository.notification(session, user_id, notification_id)
        if row is None:
            raise SocialNotFound
        return self.notification_dto(row)

    async def unread_count(self, session: AsyncSession, user_id: uuid.UUID) -> int:
        return await self.repository.unread_count(session, user_id)

    async def mark_notification_read(
        self, session: AsyncSession, user_id: uuid.UUID, notification_id: uuid.UUID
    ) -> NotificationItem:
        row = await self.repository.notification(session, user_id, notification_id)
        if row is None:
            raise SocialNotFound
        notification, _ = row
        if notification.read_at is None:
            notification.read_at = datetime.now(timezone.utc)
            await session.commit()
        row = await self.repository.notification(session, user_id, notification_id)
        return self.notification_dto(row)

    async def mark_all_read(self, session: AsyncSession, user_id: uuid.UUID) -> None:
        await self.repository.mark_all_read(
            session, user_id, datetime.now(timezone.utc)
        )
        await session.commit()

    async def delete_notification(
        self, session: AsyncSession, user_id: uuid.UUID, notification_id: uuid.UUID
    ) -> None:
        if not await self.repository.delete_notification(
            session, user_id, notification_id
        ):
            raise SocialNotFound
        await session.commit()

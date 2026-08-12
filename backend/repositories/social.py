import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import case, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from backend.models import Follow, FriendRequest, Notification, User


NotificationRow = tuple[Notification, str | None]


class SocialRepository:
    async def active_user(
        self, session: AsyncSession, user_id: uuid.UUID
    ) -> User | None:
        return await session.scalar(
            select(User).where(User.id == user_id, User.is_active.is_(True))
        )

    async def follows(
        self, session: AsyncSession, follower_id: uuid.UUID, following_id: uuid.UUID
    ) -> bool:
        return (
            await session.scalar(
                select(Follow.follower_id).where(
                    Follow.follower_id == follower_id,
                    Follow.following_id == following_id,
                )
            )
            is not None
        )

    async def follow_counts(
        self, session: AsyncSession, user_id: uuid.UUID
    ) -> tuple[int, int]:
        follower_count = await session.scalar(
            select(func.count())
            .select_from(Follow)
            .where(Follow.following_id == user_id)
        )
        following_count = await session.scalar(
            select(func.count())
            .select_from(Follow)
            .where(Follow.follower_id == user_id)
        )
        return int(follower_count or 0), int(following_count or 0)

    async def remove_follow(
        self, session: AsyncSession, follower_id: uuid.UUID, following_id: uuid.UUID
    ) -> None:
        await session.execute(
            delete(Follow).where(
                Follow.follower_id == follower_id,
                Follow.following_id == following_id,
            )
        )

    @staticmethod
    def pair_filter(first_id: uuid.UUID, second_id: uuid.UUID):
        return or_(
            (FriendRequest.sender_id == first_id)
            & (FriendRequest.receiver_id == second_id),
            (FriendRequest.sender_id == second_id)
            & (FriendRequest.receiver_id == first_id),
        )

    async def pending_between(
        self, session: AsyncSession, first_id: uuid.UUID, second_id: uuid.UUID
    ) -> FriendRequest | None:
        return await session.scalar(
            select(FriendRequest).where(
                self.pair_filter(first_id, second_id),
                FriendRequest.status == "pending",
            )
        )

    async def relationship_request(
        self, session: AsyncSession, first_id: uuid.UUID, second_id: uuid.UUID
    ) -> FriendRequest | None:
        return await session.scalar(
            select(FriendRequest)
            .where(self.pair_filter(first_id, second_id))
            .order_by(
                case((FriendRequest.status == "pending", 0), else_=1),
                FriendRequest.updated_at.desc(),
            )
            .limit(1)
        )

    async def friend_request_for_update(
        self, session: AsyncSession, request_id: uuid.UUID
    ) -> FriendRequest | None:
        return await session.scalar(
            select(FriendRequest)
            .where(FriendRequest.id == request_id)
            .with_for_update()
        )

    async def notification(
        self, session: AsyncSession, user_id: uuid.UUID, notification_id: uuid.UUID
    ) -> NotificationRow | None:
        actor = aliased(User)
        result = await session.execute(
            select(Notification, actor.username)
            .outerjoin(actor, actor.id == Notification.actor_id)
            .where(Notification.id == notification_id, Notification.user_id == user_id)
        )
        return result.one_or_none()

    async def notifications(
        self, session: AsyncSession, user_id: uuid.UUID, page: int, limit: int
    ) -> tuple[Sequence[NotificationRow], int]:
        actor = aliased(User)
        result = await session.execute(
            select(Notification, actor.username)
            .outerjoin(actor, actor.id == Notification.actor_id)
            .where(Notification.user_id == user_id)
            .order_by(Notification.created_at.desc(), Notification.id.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        total = await session.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == user_id)
        )
        return result.all(), int(total or 0)

    async def unread_count(self, session: AsyncSession, user_id: uuid.UUID) -> int:
        count = await session.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == user_id, Notification.read_at.is_(None))
        )
        return int(count or 0)

    async def mark_all_read(
        self, session: AsyncSession, user_id: uuid.UUID, read_at: datetime
    ) -> None:
        await session.execute(
            update(Notification)
            .where(Notification.user_id == user_id, Notification.read_at.is_(None))
            .values(read_at=read_at)
        )

    async def delete_notification(
        self, session: AsyncSession, user_id: uuid.UUID, notification_id: uuid.UUID
    ) -> bool:
        result = await session.execute(
            delete(Notification).where(
                Notification.id == notification_id,
                Notification.user_id == user_id,
            )
        )
        return bool(result.rowcount)

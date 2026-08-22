import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


FriendStatus = Literal["pending", "accepted", "rejected", "cancelled"]
Direction = Literal["outgoing", "incoming"]


class NotificationType(str, Enum):
    FOLLOW = "follow"
    FRIEND_REQUEST_RECEIVED = "friend_request_received"


class FollowState(BaseModel):
    target_user_id: uuid.UUID
    is_following: bool
    follower_count: int
    following_count: int


class RelationshipState(FollowState):
    friend_request_id: uuid.UUID | None = None
    direction: Direction | None = None
    status: FriendStatus | None = None


class FriendRequestItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sender_id: uuid.UUID
    receiver_id: uuid.UUID
    status: FriendStatus
    created_at: datetime
    updated_at: datetime


class NotificationItem(BaseModel):
    id: uuid.UUID
    actor_id: uuid.UUID | None
    actor_username: str | None
    type: NotificationType
    payload: dict[str, Any] | None
    read_at: datetime | None
    created_at: datetime


class NotificationPage(BaseModel):
    items: list[NotificationItem]
    page: int
    limit: int
    total: int


class UnreadCount(BaseModel):
    unread_count: int

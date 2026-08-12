import uuid
from datetime import date, datetime
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)


Username = Annotated[str, Field(min_length=3, max_length=30, pattern=r"^[a-z0-9_]+$")]
MovieId = Annotated[
    str, Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9:_-]+$")
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UserPrivate(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    username: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class UserPublic(BaseModel):
    id: uuid.UUID
    username: str
    created_at: datetime
    diary_count: int
    average_rating: float | None
    follower_count: int
    following_count: int


class UserUpdate(StrictModel):
    username: Username

    @field_validator("username", mode="before")
    @classmethod
    def normalize_username(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value


class UserSearchResponse(BaseModel):
    items: list[UserPublic]


class MovieSnapshot(StrictModel):
    movie_id: MovieId
    title: Annotated[str | None, Field(max_length=255)] = None
    poster_path: Annotated[str | None, Field(max_length=512)] = None
    release_year: Annotated[int | None, Field(ge=1870, le=2100)] = None


class WatchlistItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    movie_id: str
    title: str | None
    poster_path: str | None
    release_year: int | None
    created_at: datetime


class WatchlistPage(BaseModel):
    items: list[WatchlistItem]
    page: int
    limit: int
    total: int


class DiaryCreate(MovieSnapshot):
    rating: Annotated[float | None, Field(ge=0.5, le=5.0, multiple_of=0.5)] = None
    review: Annotated[str | None, Field(max_length=5000)] = None
    watched_at: date = Field(default_factory=date.today)
    rewatch: bool = False


class DiaryUpdate(StrictModel):
    rating: Annotated[float | None, Field(ge=0.5, le=5.0, multiple_of=0.5)] = None
    review: Annotated[str | None, Field(max_length=5000)] = None
    watched_at: date | None = None
    rewatch: bool | None = None

    @model_validator(mode="after")
    def require_change(self):
        if not self.model_fields_set:
            raise ValueError("At least one diary field is required")
        if "watched_at" in self.model_fields_set and self.watched_at is None:
            raise ValueError("watched_at cannot be null")
        if "rewatch" in self.model_fields_set and self.rewatch is None:
            raise ValueError("rewatch cannot be null")
        return self


class DiaryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    movie_id: str
    title: str | None
    poster_path: str | None
    release_year: int | None
    rating: float | None
    review: str | None
    watched_at: date
    rewatch: bool = Field(validation_alias="is_rewatch")
    created_at: datetime
    updated_at: datetime


class DiaryPage(BaseModel):
    items: list[DiaryItem]
    page: int
    limit: int
    total: int

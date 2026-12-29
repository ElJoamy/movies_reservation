from typing import ClassVar

from pydantic import Field

from src.schemas.common.fields import (
    Id,
    LongText,
    PatchModel,
    RequestModel,
    Title,
    Url,
)
from src.schemas.common.pagination import PageParams

_GENRES = "Genres of the movie; repeated values are ignored"


_POSTER = "http(s) address of the poster image"


class MovieCreateRequest(RequestModel):
    title: Title = Field(description="Movie title", examples=["Arrival"])
    description: LongText = Field(
        description="Synopsis",
        examples=["A linguist works with the military to talk to visitors."],
    )
    year: int | None = Field(
        default=None, ge=1888, le=2100, description="Release year", examples=[2016]
    )
    duration_minutes: int = Field(
        ge=1,
        le=600,
        description="Length in minutes; it defines when a showtime ends",
        examples=[116],
    )
    director: Title | None = Field(
        default=None, description="Director", examples=["Denis Villeneuve"]
    )
    poster_url: Url = Field(
        description=_POSTER, examples=["https://images.example.com/arrival.jpg"]
    )
    genre_ids: list[Id] = Field(
        min_length=1, max_length=20, description=_GENRES, examples=[[1, 2]]
    )


class MovieUpdateRequest(PatchModel):
    nullable: ClassVar[frozenset[str]] = frozenset({"year", "director"})

    title: Title | None = Field(
        default=None, description="Movie title", examples=["Arrival"]
    )
    description: LongText | None = Field(
        default=None,
        description="Synopsis",
        examples=["A linguist meets visitors."],
    )
    year: int | None = Field(
        default=None,
        ge=1888,
        le=2100,
        description="Release year; null removes it",
        examples=[2016],
    )
    duration_minutes: int | None = Field(
        default=None,
        ge=1,
        le=600,
        description="Length in minutes; locked while there are upcoming showtimes",
        examples=[116],
    )
    director: Title | None = Field(
        default=None, description="Null removes it", examples=["Denis Villeneuve"]
    )
    poster_url: Url | None = Field(
        default=None,
        description=_POSTER,
        examples=["https://images.example.com/arrival.jpg"],
    )
    genre_ids: list[Id] | None = Field(
        default=None,
        min_length=1,
        max_length=20,
        description="Replaces every genre",
        examples=[[1]],
    )


class MovieFilters(PageParams):
    search: str | None = Field(
        default=None, max_length=255, description="Part of the title"
    )
    genre_id: Id | None = Field(default=None, description="Only this genre")

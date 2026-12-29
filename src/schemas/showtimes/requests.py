from pydantic import Field

from src.schemas.common.fields import (
    CURRENCY,
    Day,
    Id,
    Instant,
    PatchModel,
    Price,
    RequestModel,
)
from src.schemas.common.pagination import PageParams

_EXAMPLE = "2030-05-20T20:00:00-04:00"


_START = "Start instant with UTC offset"


class ShowtimeCreateRequest(RequestModel):
    movie_id: Id = Field(description="Movie to show", examples=[3])
    auditorium_id: Id = Field(description="Auditorium to use", examples=[1])
    starts_at: Instant = Field(description=_START, examples=[_EXAMPLE])
    price: Price = Field(
        description=f"Price per seat in {CURRENCY}", examples=["45.00"]
    )


class ShowtimeUpdateRequest(PatchModel):
    starts_at: Instant | None = Field(
        default=None,
        description=f"{_START}; it cannot change once there are reservations",
        examples=[_EXAMPLE],
    )
    price: Price | None = Field(
        default=None,
        description="New price per seat; existing reservations keep theirs",
        examples=["50.00"],
    )


class ShowtimeFilters(PageParams):
    day: Day | None = Field(
        default=None,
        alias="date",
        description="Day in the cinema timezone",
        examples=["2030-05-20"],
    )
    movie_id: Id | None = Field(default=None, description="Only this movie")

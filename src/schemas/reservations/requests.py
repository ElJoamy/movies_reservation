from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, Field

from src.config.settings import get_cinema_settings
from src.models.reservation_models import ReservationStatus
from src.schemas.common.fields import Id, RequestModel
from src.schemas.common.pagination import PageParams

MAX_SEATS = get_cinema_settings().max_seats_per_reservation


def _unique(values: list[int]) -> list[int]:
    if len(set(values)) != len(values):
        raise ValueError("Each seat can appear only once")
    return values


class ReservationPeriod(StrEnum):
    UPCOMING = "upcoming"
    PAST = "past"


class ReservationCreateRequest(RequestModel):
    showtime_id: Id = Field(description="Showtime to attend", examples=[21])
    seat_ids: Annotated[list[Id], AfterValidator(_unique)] = Field(
        min_length=1,
        max_length=MAX_SEATS,
        description="Seat identifiers from the seat map, without repetitions",
        examples=[[15, 16]],
    )


class ReservationFilters(PageParams):
    status: ReservationStatus | None = Field(
        default=None, description="Only reservations with this status"
    )
    period: ReservationPeriod | None = Field(
        default=None, description="Showtimes that have not started, or that have"
    )


class AdminReservationFilters(ReservationFilters):
    user_id: UUID | None = Field(default=None, description="Only this user")
    showtime_id: Id | None = Field(default=None, description="Only this showtime")

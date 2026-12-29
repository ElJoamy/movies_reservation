from datetime import date, datetime

from pydantic import Field

from src.models.cinema_models import Showtime, ShowtimeStatus
from src.schemas.auditoriums.responses import AuditoriumSummary
from src.schemas.common.fields import (
    CURRENCY,
    Money,
    OrmModel,
)
from src.schemas.movies.responses import MovieResponse, MovieSummary

# The billboard has a field named `date`, which would hide the type.
CalendarDay = date


class SeatResponse(OrmModel):
    id: int = Field(description="Seat identifier used to reserve", examples=[15])
    label: str = Field(description="Row and number", examples=["B3"])
    row_label: str = Field(description="Row letter", examples=["B"])
    seat_number: int = Field(description="Number in the row", examples=[3])


class SeatAvailability(SeatResponse):
    available: bool = Field(description="Whether the seat can be reserved now")


class ShowtimeSlot(OrmModel):
    id: int = Field(description="Showtime identifier", examples=[21])
    auditorium: AuditoriumSummary = Field(description="Where it is shown")
    starts_at: datetime = Field(description="Start instant in UTC")
    ends_at: datetime = Field(description="End instant in UTC")
    price: Money = Field(
        description=f"Price per seat in {CURRENCY}", examples=["45.00"]
    )
    status: ShowtimeStatus = Field(description="Scheduled or cancelled")
    bookable: bool = Field(
        description="Scheduled and not started. It can still be sold out"
    )
    capacity: int = Field(description="Total seats", examples=[96])
    available_seats: int = Field(description="Seats not reserved", examples=[80])

    @classmethod
    def slot(cls, showtime: Showtime, reserved: int) -> "ShowtimeSlot":
        return ShowtimeSlot(
            id=showtime.id,
            auditorium=AuditoriumSummary.model_validate(showtime.auditorium),
            starts_at=showtime.starts_at,
            ends_at=showtime.ends_at,
            price=showtime.price,
            status=showtime.status,
            bookable=showtime.is_bookable,
            capacity=showtime.auditorium.capacity,
            available_seats=showtime.auditorium.capacity - reserved,
        )


class ShowtimeResponse(ShowtimeSlot):
    movie: MovieSummary = Field(description="Movie shown")

    @classmethod
    def of(cls, showtime: Showtime, reserved: int) -> "ShowtimeResponse":
        return cls(
            **dict(ShowtimeSlot.slot(showtime, reserved)),
            movie=MovieSummary.model_validate(showtime.movie),
        )


class SeatMapResponse(OrmModel):
    showtime_id: int = Field(description="Showtime identifier", examples=[21])
    capacity: int = Field(description="Total seats", examples=[96])
    available_seats: int = Field(description="Seats not reserved", examples=[80])
    seats: list[SeatAvailability] = Field(description="Seats by row and number")


class ShowtimeCancellation(OrmModel):
    showtime_id: int = Field(description="Cancelled showtime", examples=[21])
    cancelled_reservations: int = Field(
        description="Confirmed reservations cancelled with it", examples=[4]
    )


class BillboardMovie(MovieResponse):
    showtimes: list[ShowtimeSlot] = Field(description="Showtimes of the day by start")


class BillboardResponse(OrmModel):
    date: CalendarDay = Field(description="Calendar day in the cinema timezone")
    timezone: str = Field(description="Cinema timezone", examples=["America/La_Paz"])
    movies: list[BillboardMovie] = Field(description="Movies shown that day by title")

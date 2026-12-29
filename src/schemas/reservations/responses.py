from datetime import datetime

from pydantic import Field

from src.models.reservation_models import Reservation, ReservationStatus
from src.schemas.auditoriums.responses import AuditoriumSummary
from src.schemas.common.fields import CURRENCY, Money, OrmModel
from src.schemas.movies.responses import MovieSummary
from src.schemas.users.responses import UserSummary
from src.utils.clock import utc_now


class ReservedSeat(OrmModel):
    seat_id: int = Field(description="Seat identifier", examples=[15])
    label: str = Field(description="Row and number", examples=["B3"])
    price: Money = Field(description=f"Price paid in {CURRENCY}", examples=["45.00"])


class ReservedShowtime(OrmModel):
    id: int = Field(description="Showtime identifier", examples=[21])
    starts_at: datetime = Field(description="Start instant in UTC")
    ends_at: datetime = Field(description="End instant in UTC")
    movie: MovieSummary = Field(description="Movie shown")
    auditorium: AuditoriumSummary = Field(description="Where it is shown")


class ReservationResponse(OrmModel):
    id: str = Field(
        description="Reservation identifier",
        examples=["c5e0d7a2-91b4-4f38-a6cd-7b2e4f1080d9"],
    )
    status: ReservationStatus = Field(description="Confirmed or cancelled")
    showtime: ReservedShowtime = Field(description="Reserved showtime")
    seats: list[ReservedSeat] = Field(description="Seats, also after cancelling")
    total_amount: Money = Field(description=f"Total in {CURRENCY}", examples=["90.00"])
    cancellable: bool = Field(description="Whether the owner can still cancel it")
    created_at: datetime = Field(description="Reservation instant in UTC")
    cancelled_at: datetime | None = Field(description="Cancellation instant in UTC")

    @classmethod
    def of(cls, reservation: Reservation) -> "ReservationResponse":
        return cls(**_values(reservation))


class AdminReservationResponse(ReservationResponse):
    user: UserSummary = Field(description="Owner of the reservation")

    @classmethod
    def of(cls, reservation: Reservation) -> "AdminReservationResponse":
        return cls(**_values(reservation), user=UserSummary.of(reservation.user))


def _values(reservation: Reservation) -> dict[str, object]:
    return {
        "id": reservation.public_id,
        "status": reservation.status,
        "showtime": ReservedShowtime.model_validate(reservation.showtime),
        "seats": [
            ReservedSeat(seat_id=item.seat_id, label=item.seat.label, price=item.price)
            for item in reservation.seats
        ],
        "total_amount": reservation.total_amount,
        "cancellable": reservation.status is ReservationStatus.CONFIRMED
        and reservation.showtime.starts_at > utc_now(),
        "created_at": reservation.created_at,
        "cancelled_at": reservation.cancelled_at,
    }

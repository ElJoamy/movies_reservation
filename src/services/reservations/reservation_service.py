"""Booking rules.

Every write locks the showtime first, so bookings and cancellations of the same
showtime run one after another. The unique key of `reservation_seats` is the last
barrier against overbooking.
"""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.config.settings import get_cinema_settings, get_log_settings
from src.models.reservation_models import (
    Reservation,
    ReservationSeat,
    ReservationStatus,
)
from src.models.user_models import Role, User
from src.repositories import reservation_repository, showtime_repository
from src.schemas.reservations.requests import (
    AdminReservationFilters,
    ReservationCreateRequest,
)
from src.utils.clock import utc_now
from src.utils.errors import (
    ReservationNotCancellableError,
    ReservationNotFoundError,
    SeatLimitError,
    SeatNotFoundError,
    SeatsUnavailableError,
    ShowtimeNotBookableError,
    ShowtimeNotFoundError,
    duplicate_key,
)
from src.utils.logger import setup_logger

logger = setup_logger(__name__, get_log_settings())


async def create_reservation(
    db: AsyncSession, user: User, request: ReservationCreateRequest
) -> Reservation:
    showtime = await showtime_repository.lock(db, request.showtime_id)
    if showtime is None:
        raise ShowtimeNotFoundError
    if not showtime.is_bookable:
        raise ShowtimeNotBookableError
    seats = await reservation_repository.seats_in(
        db, showtime.auditorium_id, request.seat_ids
    )
    if len(seats) != len(request.seat_ids):
        raise SeatNotFoundError
    taken = await showtime_repository.reserved_seat_ids(db, showtime.id)
    if labels := [seat.label for seat in seats if seat.id in taken]:
        raise SeatsUnavailableError(f"Seats already reserved: {', '.join(labels)}")
    # Exact also for parallel requests, because the showtime is locked.
    held = await reservation_repository.held_seats(db, user.id, showtime.id)
    limit = get_cinema_settings().max_seats_per_user
    if held + len(seats) > limit:
        raise SeatLimitError(
            f"Each user can hold {limit} seats in a showtime; you have {held}"
        )

    reservation = Reservation(
        user_id=user.id,
        showtime_id=showtime.id,
        total_amount=showtime.price * len(seats),
        seats=[
            ReservationSeat(seat_id=seat.id, price=showtime.price) for seat in seats
        ],
    )
    db.add(reservation)
    try:
        await db.commit()
    except IntegrityError as error:
        await db.rollback()
        if duplicate_key(error):
            raise SeatsUnavailableError from error
        raise
    logger.info(
        "Reservation created: id=%s user=%s", reservation.public_id, user.public_id
    )
    return await _load(db, reservation.public_id)


async def _load(db: AsyncSession, reservation_id: str) -> Reservation:
    reservation = await reservation_repository.get(db, reservation_id)
    if reservation is None:
        raise ReservationNotFoundError
    return reservation


async def get_reservation(
    db: AsyncSession, viewer: User, reservation_id: str
) -> Reservation:
    reservation = await _load(db, reservation_id)
    if reservation.user_id != viewer.id and viewer.role is not Role.ADMIN:
        raise ReservationNotFoundError
    return reservation


async def search_reservations(
    db: AsyncSession, filters: AdminReservationFilters
) -> tuple[list[Reservation], int]:
    return await reservation_repository.search(db, filters, utc_now())


async def cancel_reservation(
    db: AsyncSession, user: User, reservation_id: str
) -> Reservation:
    current = await _load(db, reservation_id)
    if current.user_id != user.id:
        raise ReservationNotFoundError
    showtime = await showtime_repository.lock(db, current.showtime_id)
    reservation = await reservation_repository.lock(db, current.id)
    if showtime is None or reservation is None:
        raise ReservationNotFoundError
    now = utc_now()
    if (
        reservation.status is not ReservationStatus.CONFIRMED
        or showtime.starts_at <= now
    ):
        raise ReservationNotCancellableError
    reservation.status = ReservationStatus.CANCELLED
    reservation.cancelled_at = now
    await reservation_repository.release_seats(db, current.id)
    await db.commit()
    logger.info("Reservation cancelled: id=%s user=%s", reservation_id, user.public_id)
    return await _load(db, reservation_id)

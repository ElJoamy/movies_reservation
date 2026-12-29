"""Data access for reservations. Callers own the transaction."""

from datetime import datetime

from sqlalchemy import CursorResult, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from src.models.cinema_models import Seat, Showtime
from src.models.reservation_models import (
    Reservation,
    ReservationSeat,
    ReservationStatus,
)
from src.models.user_models import User
from src.repositories.queries import paginate
from src.schemas.reservations.requests import AdminReservationFilters, ReservationPeriod

_DETAILS = (
    joinedload(Reservation.user),
    joinedload(Reservation.showtime).options(
        joinedload(Showtime.movie), joinedload(Showtime.auditorium)
    ),
    selectinload(Reservation.seats).joinedload(ReservationSeat.seat),
)


async def search(
    db: AsyncSession, filters: AdminReservationFilters, now: datetime
) -> tuple[list[Reservation], int]:
    query = (
        select(Reservation)
        .join(Reservation.showtime)
        .options(*_DETAILS)
        .order_by(Reservation.id.desc())
    )
    if filters.user_id:
        query = query.join(Reservation.user).where(
            User.public_id == str(filters.user_id)
        )
    if filters.showtime_id:
        query = query.where(Reservation.showtime_id == filters.showtime_id)
    if filters.status:
        query = query.where(Reservation.status == filters.status)
    if filters.period is ReservationPeriod.UPCOMING:
        query = query.where(Showtime.starts_at > now)
    elif filters.period is ReservationPeriod.PAST:
        query = query.where(Showtime.starts_at <= now)
    return await paginate(db, query, filters)


async def get(db: AsyncSession, public_id: str) -> Reservation | None:
    return await db.scalar(
        select(Reservation)
        .where(Reservation.public_id == public_id)
        .options(*_DETAILS)
        .execution_options(populate_existing=True)
    )


async def lock(db: AsyncSession, reservation_id: int) -> Reservation | None:
    return await db.scalar(
        select(Reservation)
        .where(Reservation.id == reservation_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def seats_in(
    db: AsyncSession, auditorium_id: int, seat_ids: list[int]
) -> list[Seat]:
    rows = await db.scalars(
        select(Seat)
        .where(Seat.auditorium_id == auditorium_id, Seat.id.in_(seat_ids))
        .order_by(Seat.id)
    )
    return list(rows)


async def held_seats(db: AsyncSession, user_id: int, showtime_id: int) -> int:
    count = await db.scalar(
        select(func.count())
        .select_from(ReservationSeat)
        .join(Reservation, Reservation.id == ReservationSeat.reservation_id)
        .where(
            Reservation.user_id == user_id,
            Reservation.showtime_id == showtime_id,
            ReservationSeat.is_active.is_(True),
        )
    )
    return count or 0


async def release_seats(db: AsyncSession, reservation_id: int) -> None:
    await db.execute(
        update(ReservationSeat)
        .where(ReservationSeat.reservation_id == reservation_id)
        .values(is_active=None)
    )


async def cancel_showtime(db: AsyncSession, showtime_id: int, now: datetime) -> int:
    await db.execute(
        update(ReservationSeat)
        .where(ReservationSeat.showtime_id == showtime_id)
        .values(is_active=None)
    )
    result = await db.execute(
        update(Reservation)
        .where(
            Reservation.showtime_id == showtime_id,
            Reservation.status == ReservationStatus.CONFIRMED,
        )
        .values(status=ReservationStatus.CANCELLED, cancelled_at=now)
    )
    assert isinstance(result, CursorResult)  # noqa: S101
    return result.rowcount

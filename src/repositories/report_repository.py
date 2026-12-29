"""Aggregated queries of the reports. Callers own the transaction."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import Row, Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.cinema_models import Auditorium, Movie, Showtime, ShowtimeStatus
from src.models.reservation_models import ReservationSeat
from src.schemas.common.pagination import PageParams

# Active seats belong to confirmed reservations. Summing them per showtime first
# avoids counting the capacity once per seat.
_SOLD = (
    select(
        ReservationSeat.showtime_id,
        func.count().label("seats"),
        func.sum(ReservationSeat.price).label("revenue"),
    )
    .where(ReservationSeat.is_active.is_(True))
    .group_by(ReservationSeat.showtime_id)
    .subquery()
)
_CAPACITY = Auditorium.row_count * Auditorium.seats_per_row
_SEATS = func.coalesce(_SOLD.c.seats, 0)
_REVENUE = func.coalesce(_SOLD.c.revenue, 0)


def _joined(
    query: Select[Any], start: datetime, end: datetime, movie_id: int | None
) -> Select[Any]:
    query = (
        query.select_from(Showtime)
        .join(Showtime.movie)
        .join(Showtime.auditorium)
        .outerjoin(_SOLD, _SOLD.c.showtime_id == Showtime.id)
        .where(Showtime.starts_at >= start, Showtime.starts_at < end)
    )
    return query.where(Showtime.movie_id == movie_id) if movie_id else query


async def list_showtimes(
    db: AsyncSession,
    start: datetime,
    end: datetime,
    movie_id: int | None,
    params: PageParams,
) -> tuple[Sequence[Row[Any]], int]:
    total = await db.scalar(_joined(select(func.count()), start, end, movie_id))
    query = _joined(
        select(
            Showtime.id.label("showtime_id"),
            Showtime.movie_id,
            Movie.title.label("movie_title"),
            Auditorium.name.label("auditorium_name"),
            Showtime.starts_at,
            Showtime.status,
            _CAPACITY.label("capacity"),
            _SEATS.label("reserved_seats"),
            _REVENUE.label("revenue"),
        ),
        start,
        end,
        movie_id,
    )
    rows = await db.execute(
        query.order_by(Showtime.starts_at, Showtime.id)
        .limit(params.page_size)
        .offset(params.offset)
    )
    return rows.all(), total or 0


async def revenue_by_movie(
    db: AsyncSession, start: datetime, end: datetime
) -> Sequence[Row[Any]]:
    revenue = func.sum(_REVENUE)
    query = _joined(
        select(
            Movie.id.label("movie_id"),
            Movie.title.label("movie_title"),
            func.count().label("showtimes"),
            func.sum(_CAPACITY).label("capacity"),
            func.sum(_SEATS).label("reserved_seats"),
            revenue.label("revenue"),
        ),
        start,
        end,
        None,
    )
    rows = await db.execute(
        query.where(Showtime.status == ShowtimeStatus.SCHEDULED)
        .group_by(Movie.id, Movie.title)
        .order_by(revenue.desc(), Movie.title, Movie.id)
    )
    return rows.all()

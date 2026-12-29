"""Data access for showtimes. Callers own the transaction."""

from collections.abc import Iterable
from datetime import datetime

from sqlalchemy import Select, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from src.models.cinema_models import Movie, Showtime, ShowtimeStatus
from src.models.reservation_models import Reservation, ReservationSeat
from src.repositories.queries import paginate
from src.schemas.common.pagination import PageParams


def _detailed() -> Select[tuple[Showtime]]:
    return select(Showtime).options(
        joinedload(Showtime.movie), joinedload(Showtime.auditorium)
    )


async def search(
    db: AsyncSession,
    params: PageParams,
    period: tuple[datetime, datetime] | None,
    movie_id: int | None,
) -> tuple[list[Showtime], int]:
    query = _detailed().order_by(Showtime.starts_at, Showtime.id)
    if period:
        query = query.where(
            Showtime.starts_at >= period[0], Showtime.starts_at < period[1]
        )
    if movie_id:
        query = query.where(Showtime.movie_id == movie_id)
    return await paginate(db, query, params)


async def scheduled_between(
    db: AsyncSession, start: datetime, end: datetime
) -> list[Showtime]:
    rows = await db.scalars(
        _detailed()
        .options(joinedload(Showtime.movie).options(selectinload(Movie.genres)))
        .where(
            Showtime.status == ShowtimeStatus.SCHEDULED,
            Showtime.starts_at >= start,
            Showtime.starts_at < end,
        )
        .order_by(Showtime.starts_at, Showtime.id)
    )
    return list(rows)


async def get(db: AsyncSession, showtime_id: int) -> Showtime | None:
    return await db.scalar(
        _detailed()
        .where(Showtime.id == showtime_id)
        .execution_options(populate_existing=True)
    )


async def lock(db: AsyncSession, showtime_id: int) -> Showtime | None:
    return await db.scalar(
        select(Showtime)
        .where(Showtime.id == showtime_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def overlaps(
    db: AsyncSession,
    auditorium_id: int,
    start: datetime,
    end: datetime,
    excluding: int | None = None,
) -> bool:
    condition = (
        exists()
        .where(Showtime.auditorium_id == auditorium_id)
        .where(Showtime.status == ShowtimeStatus.SCHEDULED)
        .where(Showtime.starts_at < end, Showtime.ends_at > start)
    )
    if excluding:
        condition = condition.where(Showtime.id != excluding)
    return bool(await db.scalar(select(condition)))


async def movie_in_use(
    db: AsyncSession, movie_id: int, scheduled_after: datetime | None = None
) -> bool:
    condition = exists().where(Showtime.movie_id == movie_id)
    if scheduled_after:
        condition = condition.where(
            Showtime.status == ShowtimeStatus.SCHEDULED,
            Showtime.ends_at > scheduled_after,
        )
    return bool(await db.scalar(select(condition)))


async def reserved_counts(
    db: AsyncSession, showtime_ids: Iterable[int]
) -> dict[int, int]:
    rows = await db.execute(
        select(ReservationSeat.showtime_id, func.count())
        .where(
            ReservationSeat.showtime_id.in_(showtime_ids),
            ReservationSeat.is_active.is_(True),
        )
        .group_by(ReservationSeat.showtime_id)
    )
    return {showtime_id: count for showtime_id, count in rows}


async def reserved_seat_ids(db: AsyncSession, showtime_id: int) -> set[int]:
    rows = await db.scalars(
        select(ReservationSeat.seat_id).where(
            ReservationSeat.showtime_id == showtime_id,
            ReservationSeat.is_active.is_(True),
        )
    )
    return set(rows)


async def has_reservations(db: AsyncSession, showtime_id: int) -> bool:
    found = await db.scalar(
        select(exists().where(Reservation.showtime_id == showtime_id))
    )
    return bool(found)

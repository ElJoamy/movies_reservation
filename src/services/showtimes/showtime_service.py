"""Scheduling rules. Locks are always taken movie, auditorium, showtime."""

from datetime import date, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from src.config.settings import get_cinema_settings, get_log_settings
from src.models.cinema_models import Movie, Seat, Showtime, ShowtimeStatus
from src.repositories import (
    auditorium_repository,
    movie_repository,
    reservation_repository,
    showtime_repository,
)
from src.schemas.common.pagination import PageParams
from src.schemas.showtimes.requests import ShowtimeCreateRequest, ShowtimeUpdateRequest
from src.utils.clock import day_bounds, utc_now
from src.utils.errors import (
    AuditoriumNotFoundError,
    MovieNotFoundError,
    ShowtimeHasReservationsError,
    ShowtimeNotEditableError,
    ShowtimeNotFoundError,
    ShowtimeOverlapError,
    ShowtimeTooSoonError,
)
from src.utils.logger import setup_logger

logger = setup_logger(__name__, get_log_settings())


async def search_showtimes(
    db: AsyncSession, params: PageParams, day: date | None, movie_id: int | None
) -> tuple[list[tuple[Showtime, int]], int]:
    period = day_bounds(day, get_cinema_settings().zone) if day else None
    showtimes, total = await showtime_repository.search(db, params, period, movie_id)
    return await _with_counts(db, showtimes), total


async def get_billboard(
    db: AsyncSession, day: date | None
) -> tuple[date, list[tuple[Movie, list[tuple[Showtime, int]]]]]:
    zone = get_cinema_settings().zone
    day = day or utc_now().astimezone(zone).date()
    showtimes = await showtime_repository.scheduled_between(db, *day_bounds(day, zone))
    movies: dict[int, tuple[Movie, list[tuple[Showtime, int]]]] = {}
    for showtime, reserved in await _with_counts(db, showtimes):
        entry = movies.setdefault(showtime.movie_id, (showtime.movie, []))
        entry[1].append((showtime, reserved))
    return day, sorted(movies.values(), key=lambda entry: entry[0].title.casefold())


async def _with_counts(
    db: AsyncSession, showtimes: list[Showtime]
) -> list[tuple[Showtime, int]]:
    if not showtimes:
        return []
    counts = await showtime_repository.reserved_counts(
        db, [item.id for item in showtimes]
    )
    return [(item, counts.get(item.id, 0)) for item in showtimes]


async def get_showtime(db: AsyncSession, showtime_id: int) -> tuple[Showtime, int]:
    showtime = await showtime_repository.get(db, showtime_id)
    if showtime is None:
        raise ShowtimeNotFoundError
    return (await _with_counts(db, [showtime]))[0]


async def get_seat_map(
    db: AsyncSession, showtime_id: int
) -> tuple[Showtime, list[Seat], set[int]]:
    showtime, _ = await get_showtime(db, showtime_id)
    seats = await auditorium_repository.seats(db, showtime.auditorium_id)
    reserved = await showtime_repository.reserved_seat_ids(db, showtime_id)
    return showtime, seats, reserved


async def create_showtime(
    db: AsyncSession, request: ShowtimeCreateRequest
) -> tuple[Showtime, int]:
    movie = await movie_repository.lock(db, request.movie_id, shared=True)
    if movie is None:
        raise MovieNotFoundError
    if await auditorium_repository.lock(db, request.auditorium_id) is None:
        raise AuditoriumNotFoundError
    ends_at = await _check_slot(db, request.auditorium_id, movie, request.starts_at)
    showtime = Showtime(**request.model_dump(), ends_at=ends_at)
    db.add(showtime)
    await db.commit()
    return await get_showtime(db, showtime.id)


async def _check_slot(
    db: AsyncSession,
    auditorium_id: int,
    movie: Movie,
    starts_at: datetime,
    excluding: int | None = None,
) -> datetime:
    cinema = get_cinema_settings()
    notice = timedelta(minutes=cinema.minimum_lead_minutes)
    if starts_at < utc_now() + notice:
        raise ShowtimeTooSoonError(
            "The showtime needs at least "
            f"{cinema.minimum_lead_minutes} minutes of notice"
        )
    ends_at = starts_at + timedelta(minutes=movie.duration_minutes)
    cleaning = timedelta(minutes=cinema.cleaning_minutes)
    if await showtime_repository.overlaps(
        db, auditorium_id, starts_at - cleaning, ends_at + cleaning, excluding
    ):
        raise ShowtimeOverlapError
    return ends_at


async def update_showtime(
    db: AsyncSession, showtime_id: int, request: ShowtimeUpdateRequest
) -> tuple[Showtime, int]:
    current, _ = await get_showtime(db, showtime_id)
    movie = await movie_repository.lock(db, current.movie_id, shared=True)
    await auditorium_repository.lock(db, current.auditorium_id)
    showtime = await showtime_repository.lock(db, showtime_id)
    if showtime is None or movie is None:
        raise ShowtimeNotFoundError
    _require_editable(showtime)
    if request.starts_at is not None and request.starts_at != showtime.starts_at:
        if await showtime_repository.has_reservations(db, showtime_id):
            raise ShowtimeHasReservationsError
        showtime.ends_at = await _check_slot(
            db, showtime.auditorium_id, movie, request.starts_at, showtime_id
        )
        showtime.starts_at = request.starts_at
    if request.price is not None:
        showtime.price = request.price
    await db.commit()
    return await get_showtime(db, showtime_id)


def _require_editable(showtime: Showtime) -> None:
    if not showtime.is_bookable:
        raise ShowtimeNotEditableError


async def cancel_showtime(db: AsyncSession, showtime_id: int) -> int:
    showtime = await showtime_repository.lock(db, showtime_id)
    if showtime is None:
        raise ShowtimeNotFoundError
    _require_editable(showtime)
    showtime.status = ShowtimeStatus.CANCELLED
    cancelled = await reservation_repository.cancel_showtime(db, showtime_id, utc_now())
    await db.commit()
    logger.info("Showtime cancelled: id=%s reservations=%s", showtime_id, cancelled)
    return cancelled


async def delete_showtime(db: AsyncSession, showtime_id: int) -> None:
    showtime = await showtime_repository.lock(db, showtime_id)
    if showtime is None:
        raise ShowtimeNotFoundError
    if await showtime_repository.has_reservations(db, showtime_id):
        raise ShowtimeHasReservationsError
    await db.delete(showtime)
    await db.commit()

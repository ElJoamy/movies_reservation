"""Occupancy and revenue by showtime and by movie."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from src.config.settings import get_cinema_settings
from src.repositories import report_repository
from src.schemas.reports.requests import DateRange, ShowtimeReportFilters
from src.schemas.reports.responses import MovieRevenue, RevenueReport, ShowtimeReportRow
from src.utils.clock import day_bounds
from src.utils.errors import InvalidDateRangeError

MAX_DAYS = 366


def _occupancy(capacity: int, reserved: int, revenue: Decimal) -> dict[str, Any]:
    return {
        "capacity": capacity,
        "reserved_seats": reserved,
        "occupancy_rate": round(reserved / capacity, 4) if capacity else 0.0,
        "revenue": revenue,
    }


def _bounds(date_from: date, date_to: date) -> tuple[datetime, datetime]:
    if not 0 <= (date_to - date_from).days < MAX_DAYS:
        raise InvalidDateRangeError
    zone = get_cinema_settings().zone
    return day_bounds(date_from, zone)[0], day_bounds(date_to, zone)[1]


async def get_showtime_report(
    db: AsyncSession, filters: ShowtimeReportFilters
) -> tuple[list[ShowtimeReportRow], int]:
    start, end = _bounds(filters.date_from, filters.date_to)
    rows, total = await report_repository.list_showtimes(
        db, start, end, filters.movie_id, filters
    )
    return [
        ShowtimeReportRow(
            showtime_id=row.showtime_id,
            movie_id=row.movie_id,
            movie_title=row.movie_title,
            auditorium_name=row.auditorium_name,
            starts_at=row.starts_at,
            status=row.status,
            **_occupancy(row.capacity, row.reserved_seats, row.revenue),
        )
        for row in rows
    ], total


async def get_revenue_report(db: AsyncSession, period: DateRange) -> RevenueReport:
    start, end = _bounds(period.date_from, period.date_to)
    movies = [
        MovieRevenue(
            movie_id=row.movie_id,
            movie_title=row.movie_title,
            showtimes=row.showtimes,
            **_occupancy(int(row.capacity), int(row.reserved_seats), row.revenue),
        )
        for row in await report_repository.revenue_by_movie(db, start, end)
    ]
    return RevenueReport(
        date_from=period.date_from,
        date_to=period.date_to,
        currency=get_cinema_settings().currency,
        showtimes=sum(movie.showtimes for movie in movies),
        movies=movies,
        **_occupancy(
            sum(movie.capacity for movie in movies),
            sum(movie.reserved_seats for movie in movies),
            sum((movie.revenue for movie in movies), Decimal(0)),
        ),
    )

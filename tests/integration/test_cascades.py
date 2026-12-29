"""What the database itself allows, even without the services."""

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, OperationalError

from src.config.database import get_session_factory
from src.models.cinema_models import Showtime
from src.models.reservation_models import Reservation, ReservationSeat
from src.models.user_models import User, UserSession
from tests.conftest import Catalog, Client, in_hours, reserve


async def _count(entity: type[object]) -> int:
    async with get_session_factory()() as session:
        return await session.scalar(select(func.count()).select_from(entity)) or 0


async def test_deleting_a_user_deletes_what_is_theirs(
    user: Client, catalog: Catalog
) -> None:
    showtime_id = await catalog.showtime()
    seats = await catalog.seat_ids(showtime_id)
    assert (await reserve(user, showtime_id, seats[:2])).status_code == 201
    sessions = await _count(UserSession)

    async with get_session_factory()() as session:
        owner = await session.scalar(select(User).where(User.public_id == user.user_id))
        await session.delete(owner)
        await session.commit()

    for entity in (Reservation, ReservationSeat):
        assert await _count(entity) == 0
    assert await _count(UserSession) == sessions - 1
    assert await _count(Showtime) == 1
    showtime = await catalog.admin.data("GET", f"/showtimes/{showtime_id}")
    assert showtime["available_seats"] == 10


@pytest.mark.parametrize(
    "table",
    ["cinema_genres", "cinema_movies", "cinema_auditoriums", "cinema_showtimes"],
)
async def test_the_catalog_in_use_cannot_be_deleted(
    user: Client, catalog: Catalog, table: str
) -> None:
    showtime_id = await catalog.showtime()
    seats = await catalog.seat_ids(showtime_id)
    await reserve(user, showtime_id, seats[:1])

    async with get_session_factory()() as session:
        with pytest.raises(IntegrityError):
            await session.execute(text(f"DELETE FROM {table}"))


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE reservations SET status = 'cancelled'",
        "UPDATE reservations SET cancelled_at = created_at",
        "UPDATE reservations SET total_amount = -1",
        "UPDATE reservation_seats SET price = -1",
        "UPDATE reservation_seats SET showtime_id = :other",
        "UPDATE cinema_movies SET duration_minutes = 0",
    ],
)
async def test_the_database_rejects_contradictions(
    user: Client, catalog: Catalog, statement: str
) -> None:
    showtime_id = await catalog.showtime()
    other = await catalog.showtime(in_hours(72))
    await reserve(user, showtime_id, (await catalog.seat_ids(showtime_id))[:1])

    values = {"other": other} if ":other" in statement else {}
    async with get_session_factory()() as session:
        with pytest.raises((IntegrityError, OperationalError)):
            await session.execute(text(statement), values)

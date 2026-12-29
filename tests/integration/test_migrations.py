"""The schema of the application before Alembic keeps its data."""

import asyncio
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text

from alembic import command
from src.config.database import close_database, get_session_factory
from tests.conftest import image, stored_photos

LEGACY = Path(__file__).parents[1] / "fixtures/legacy_schema.sql"
CONFIG = Config("alembic.ini")

LEGACY_ROWS = """
INSERT INTO user (name, lastname, nickname, email, password, country_code,
    phone_number, country, user_role)
VALUES ('a', 'b', 'c', 'old@example.com', 'x', '+591', '70000001', 'Bolivia', 'user');
INSERT INTO genre (name) VALUES ('Drama');
INSERT INTO movie (title, genre_id) VALUES ('Old', 1);
INSERT INTO showtime (movie_id, show_datetime) VALUES (1, '2030-01-05 20:00:00');
INSERT INTO seat (showtime_id, seat_number, is_reserved)
VALUES (1, 'A1', 0), (1, 'E10', 1);
INSERT INTO reservation (user_id, showtime_id, seat_id) VALUES (1, 1, 2)
"""


async def _execute(script: str) -> None:
    async with get_session_factory()() as session:
        for statement in script.split(";"):
            if statement.strip():
                await session.execute(text(statement))
        await session.commit()
    await close_database()


async def _drop_everything() -> None:
    async with get_session_factory()() as session:
        await session.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        for table in await session.scalars(text("SHOW TABLES")):
            await session.execute(text(f"DROP TABLE `{table}`"))
    await close_database()


async def _row(query: str) -> tuple[object, ...]:
    async with get_session_factory()() as session:
        row = (await session.execute(text(query))).one()
    await close_database()
    return tuple(row)


@pytest.fixture
def legacy_database() -> Iterator[None]:
    asyncio.run(close_database())
    asyncio.run(_drop_everything())
    asyncio.run(_execute(LEGACY.read_text()))
    yield
    asyncio.run(_drop_everything())
    command.upgrade(CONFIG, "head")


def test_legacy_database_is_converted(legacy_database: None) -> None:
    asyncio.run(_execute(LEGACY_ROWS))

    command.stamp(CONFIG, "0001")
    command.upgrade(CONFIG, "head")

    # 20:00 in La Paz is midnight in UTC, and the default duration is two hours.
    assert asyncio.run(_row("SELECT starts_at, ends_at FROM cinema_showtimes")) == (
        datetime(2030, 1, 6, 0, 0),  # noqa: DTZ001
        datetime(2030, 1, 6, 2, 0),  # noqa: DTZ001
    )
    query = (
        "SELECT r.status, s.row_label, s.seat_number, rs.is_active "
        "FROM reservations r "
        "JOIN reservation_seats rs ON rs.reservation_id = r.id "
        "JOIN cinema_auditorium_seats s ON s.id = rs.seat_id"
    )
    assert asyncio.run(_row(query)) == ("confirmed", "E", 10, 1)
    assert asyncio.run(_row("SELECT movie_id, genre_id FROM cinema_movie_genres")) == (
        1,
        1,
    )
    command.check(CONFIG)


def test_conventions_can_be_reverted_without_losing_rows(
    legacy_database: None,
) -> None:
    asyncio.run(_execute(LEGACY_ROWS.replace("old@", "Old@")))
    command.stamp(CONFIG, "0001")
    command.upgrade(CONFIG, "head")
    user = "SELECT email, role, CHAR_LENGTH(public_id), credentials_version FROM users"
    assert asyncio.run(_row(user)) == ("old@example.com", "user", 36, 0)

    command.downgrade(CONFIG, "0005")
    photo = f"UPDATE users SET has_photo = 1, profile_photo = 0x{image().hex()}"
    asyncio.run(_execute(photo))
    command.upgrade(CONFIG, "head")
    query = "SELECT full_name, is_active, photo_filename FROM users"
    full_name, is_active, filename = asyncio.run(_row(query))
    assert (full_name, is_active) == ("a b", 1)
    assert filename in stored_photos()

    command.downgrade(CONFIG, "0004")
    query = "SELECT name, lastname, has_photo, LEFT(profile_photo, 4) FROM user"
    assert asyncio.run(_row(query)) == ("a", "b", 1, b"\x89PNG")
    assert asyncio.run(_row("SELECT id, user_role FROM user")) == (1, "user")
    assert asyncio.run(_row("SELECT status, user_id FROM reservation")) == (
        "confirmed",
        1,
    )
    command.upgrade(CONFIG, "head")

    assert asyncio.run(_row("SELECT status, user_id FROM reservations")) == (
        "confirmed",
        1,
    )
    command.check(CONFIG)


def test_unconvertible_data_stops_before_any_change(legacy_database: None) -> None:
    asyncio.run(_execute(LEGACY_ROWS.replace("'E10'", "'Z99'")))
    command.stamp(CONFIG, "0001")

    with pytest.raises(RuntimeError, match="1 reserved seats outside A1-E10"):
        command.upgrade(CONFIG, "head")

    assert asyncio.run(_row("SELECT COUNT(*) FROM reservation")) == (1,)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ("UPDATE users SET name = REPEAT('x', 100), lastname = name", "1 users whose"),
        ("INSERT INTO user_photos VALUES (1, 'heic', NOW())", "1 photos that are not"),
    ],
)
def test_users_that_do_not_fit_stop_the_upgrade(
    legacy_database: None, change: str, message: str
) -> None:
    asyncio.run(_execute(LEGACY_ROWS))
    command.stamp(CONFIG, "0001")
    command.upgrade(CONFIG, "0006")
    asyncio.run(_execute(change))
    files = stored_photos()

    with pytest.raises(RuntimeError, match=message):
        command.upgrade(CONFIG, "head")

    assert asyncio.run(_row("SELECT COUNT(*) FROM genres")) == (1,)
    assert stored_photos() == files


def test_inactive_users_stop_the_downgrade(legacy_database: None) -> None:
    asyncio.run(_execute(LEGACY_ROWS))
    command.stamp(CONFIG, "0001")
    command.upgrade(CONFIG, "head")
    asyncio.run(_execute("UPDATE users SET is_active = 0"))

    with pytest.raises(RuntimeError, match="1 inactive users"):
        command.downgrade(CONFIG, "0006")


def test_models_match_the_migrations() -> None:
    asyncio.run(close_database())

    command.check(CONFIG)

    assert len(ScriptDirectory.from_config(CONFIG).get_heads()) == 1

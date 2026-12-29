"""Operator commands. They need access to the server.

python -m src.cli seed          # the first admin
python -m src.cli seed --demo   # and a catalog to try the API
"""

import argparse
import asyncio
import sys
from datetime import datetime, time, timedelta
from decimal import Decimal
from urllib.parse import quote

from pydantic import ValidationError
from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config.database import (
    close_database,
    get_session_factory,
)
from src.config.settings import (
    SeedSettings,
    get_cinema_settings,
    get_seed_settings,
)
from src.models.cinema_models import Movie
from src.models.user_models import Role, User
from src.schemas.auditoriums.requests import AuditoriumCreateRequest
from src.schemas.auth.requests import RegisterRequest
from src.schemas.movies.requests import MovieCreateRequest
from src.schemas.showtimes.requests import ShowtimeCreateRequest
from src.services.auditoriums import auditorium_service
from src.services.auth import registration_service
from src.services.genres import genre_service
from src.services.movies import movie_service
from src.services.showtimes import showtime_service
from src.utils.clock import utc_now

DEMO_MOVIES = (
    (
        "The Last Projection",
        "The owner of an old cinema prepares its final night.",
        112,
        ("Drama",),
    ),
    (
        "Orbit Nine",
        "A crew looks for the station that stopped answering.",
        134,
        ("Science fiction", "Adventure"),
    ),
    (
        "Llamas on the Run",
        "Three llamas escape from a fair and cross the city.",
        95,
        ("Comedy", "Adventure"),
    ),
)
DEMO_HOURS = (16, 19, 22)


async def seed_admin(db: AsyncSession, settings: SeedSettings) -> str:
    if await db.scalar(select(exists().where(User.role == Role.ADMIN))):
        return "An admin already exists; nothing to create"
    if not settings.email or not settings.password:
        raise ValueError("Set SEED_ADMIN_EMAIL and SEED_ADMIN_PASSWORD")
    request = RegisterRequest(
        full_name=settings.full_name,
        email=settings.email,
        password=settings.password.get_secret_value(),
    )
    await registration_service.register_user(db, request, Role.ADMIN)
    return "Initial admin created"


async def seed_demo(db: AsyncSession) -> str:
    if await db.scalar(select(exists().where(Movie.id.is_not(None)))):
        return "The catalog is not empty; demo data skipped"
    ids = {genre.name: genre.id for genre in await genre_service.list_genres(db)}
    for name in sorted({name for *_, names in DEMO_MOVIES for name in names}):
        if name not in ids:
            ids[name] = (await genre_service.create_genre(db, name)).id
    room = await auditorium_service.create_auditorium(
        db, AuditoriumCreateRequest(name="Demo room", row_count=8, seats_per_row=12)
    )
    created = [
        await movie_service.create_movie(
            db,
            MovieCreateRequest(
                title=title,
                description=description,
                poster_url=f"https://placehold.co/400x600?text={quote(title)}",
                duration_minutes=minutes,
                genre_ids=[ids[name] for name in names],
            ),
        )
        for title, description, minutes, names in DEMO_MOVIES
    ]
    cinema = get_cinema_settings()
    today = utc_now().astimezone(cinema.zone).date()
    for day in range(1, 8):
        for movie, hour in zip(created, DEMO_HOURS, strict=True):
            starts_at = datetime.combine(
                today + timedelta(days=day), time(hour), tzinfo=cinema.zone
            )
            await showtime_service.create_showtime(
                db,
                ShowtimeCreateRequest(
                    movie_id=movie.id,
                    auditorium_id=room.id,
                    starts_at=starts_at,
                    price=Decimal("45.00"),
                ),
            )
    return "Demo movies and seven days of showtimes created"


async def seed(demo: bool) -> None:
    try:
        async with get_session_factory()() as db:
            print(await seed_admin(db, get_seed_settings()))
            if demo:
                print(await seed_demo(db))
    finally:
        await close_database()


def _parse() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m src.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    options = commands.add_parser("seed", help="create the first admin; safe to repeat")
    options.add_argument("--demo", action="store_true", help="also create demo data")
    return parser.parse_args()


def main() -> None:
    arguments = _parse()
    try:
        asyncio.run(seed(arguments.demo))
    except ValidationError as error:
        # The rejected values are left out: one of them is the password.
        details = "; ".join(
            f"{'.'.join(map(str, item['loc']))}: {item['msg']}"
            for item in error.errors()
        )
        sys.exit(f"Invalid SEED_ADMIN_* values: {details}")
    except ValueError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()

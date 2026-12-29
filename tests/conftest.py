"""Integration fixtures on a real MySQL.

The database is always `DB_NAME` with the `_test` suffix on a local server, so
running the tests cannot touch development data.
"""

import os
import tempfile
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AsyncExitStack
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from io import BytesIO
from itertools import count
from pathlib import Path
from typing import Any

import pytest
from dotenv import dotenv_values
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from PIL import Image
from sqlalchemy import update

# Only the MySQL server comes from .env; the rest cannot alter the results.
_DOTENV = dotenv_values(Path(__file__).parents[1] / ".env")
_SERVER = {
    name: value
    for name in ("DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD", "DB_NAME")
    if (value := os.environ.get(name) or _DOTENV.get(name))
}
if _SERVER.get("DB_HOST", "localhost") not in {"localhost", "127.0.0.1", "::1"}:
    pytest.exit("The tests empty a database, so DB_HOST must be local", returncode=2)
_LOGS = tempfile.TemporaryDirectory()
_PHOTOS = tempfile.TemporaryDirectory()
_NAME = _SERVER.get("DB_NAME", "movies_reservation").removesuffix("_test")
# The unit tests need no server, but its user and password are required settings.
os.environ |= (
    {"DB_USER": "root", "DB_PASSWORD": ""}
    | _SERVER
    | {
        "ENV_FILE": os.devnull,
        "DB_NAME": f"{_NAME}_test",
        "DB_SSL_CA": "",
        "APP_ENVIRONMENT": "test",
        "APP_LOG_LEVEL": "INFO",
        "APP_LOG_DIRECTORY": _LOGS.name,
        "APP_PHOTO_DIRECTORY": _PHOTOS.name,
        "GEOIP_DATABASE_PATH": "",
        "APP_TRUSTED_PROXIES": "127.0.0.1",
        "APP_MAX_REQUEST_BODY_BYTES": "65536",
        "JWT_SECRET": "test-secret-with-more-than-32-characters",
        "JWT_COOKIE_SECURE": "false",
        "APP_MAX_PHOTO_BYTES": "2097152",
        "LOGIN_MAX_ATTEMPTS": "3",
        "LOGIN_ACCOUNT_MAX_ATTEMPTS": "5",
        "LOGIN_LOCK_MINUTES": "15",
        "RATE_LIMIT_IP_MAX_REQUESTS": "1000",
        "RATE_LIMIT_IP_WINDOW_SECONDS": "60",
        "CINEMA_TIMEZONE": "America/La_Paz",
        "CINEMA_CURRENCY": "BOB",
        "CINEMA_CLEANING_MINUTES": "15",
        "CINEMA_MINIMUM_LEAD_MINUTES": "30",
        "CINEMA_MAX_SEATS_PER_RESERVATION": "10",
        "CINEMA_MAX_SEATS_PER_USER": "10",
        "SWAGGER_DOCS_PREFIX": "/backend/movies-reservation",
        "SWAGGER_EXTRA_UIS": "scalar,rapidoc,workflows",
        "SWAGGER_USERNAME": "docs",
        "SWAGGER_PASSWORD": "docs-password",
        "CORS_ALLOWED_ORIGINS": "http://localhost:3000",
        "TRUSTED_HOST_ALLOWED_HOSTS": "localhost,testserver",
    }
)

from src.app import create_app
from src.config.database import get_session_factory
from src.models.cinema_models import Showtime
from src.models.user_models import Role, User

PASSWORD = "Cinema-2580"
_sequence = count(1)


@dataclass
class Client:
    """HTTP client of one user, with its cookies and CSRF header."""

    http: AsyncClient
    user_id: str = ""
    email: str = ""

    async def call(self, method: str, path: str, **options: Any) -> Response:
        return await self.http.request(method, f"/api/v1{path}", **options)

    async def data(self, method: str, path: str, **options: Any) -> Any:
        response = await self.call(method, path, **options)
        assert response.is_success, response.text
        return response.json()["data"]

    async def login(self, password: str = PASSWORD) -> Response:
        response = await self.call(
            "POST", "/auth/login", json={"email": self.email, "password": password}
        )
        if response.is_success:
            self.use_csrf(response)
        return response

    def use_csrf(self, response: Response) -> None:
        self.http.headers["X-CSRF-Token"] = response.json()["data"]["csrf_token"]


ClientFactory = Callable[..., Awaitable[Client]]


def registration(**changes: Any) -> dict[str, Any]:
    number = next(_sequence)
    return {
        "full_name": "Ana Rojas",
        "email": f"user{number}@example.com",
        "password": PASSWORD,
    } | changes


@pytest.fixture(scope="session")
def app() -> FastAPI:
    return create_app()


@pytest.fixture
async def new_client(app: FastAPI) -> AsyncIterator[ClientFactory]:
    async with AsyncExitStack() as stack:

        async def create(role: Role | None = Role.USER) -> Client:
            http = await stack.enter_async_context(
                AsyncClient(transport=ASGITransport(app), base_url="http://testserver")
            )
            client = Client(http)
            if role is None:
                return client
            body = registration()
            user = await client.data("POST", "/auth/register", json=body)
            client.user_id, client.email = user["id"], user["email"]
            if role is Role.ADMIN:
                async with get_session_factory()() as session:
                    await session.execute(
                        update(User)
                        .where(User.public_id == client.user_id)
                        .values(role=Role.ADMIN)
                    )
                    await session.commit()
            assert (await client.login()).status_code == 200
            return client

        yield create


@pytest.fixture
async def anonymous(new_client: ClientFactory) -> Client:
    return await new_client(None)


@pytest.fixture
async def user(new_client: ClientFactory) -> Client:
    return await new_client()


@pytest.fixture
async def admin(new_client: ClientFactory) -> Client:
    return await new_client(Role.ADMIN)


@dataclass
class Catalog:
    """Minimal catalog: one genre, one 120-minute movie and one 2x5 room."""

    admin: Client
    genre_id: int
    movie_id: int
    auditorium_id: int

    async def schedule(self, starts_at: datetime, price: str = "45.50") -> Response:
        return await self.admin.call(
            "POST",
            "/showtimes",
            json={
                "movie_id": self.movie_id,
                "auditorium_id": self.auditorium_id,
                "starts_at": starts_at.isoformat(),
                "price": price,
            },
        )

    async def showtime(self, starts_at: datetime | None = None) -> int:
        response = await self.schedule(starts_at or in_hours(48))
        assert response.status_code == 201, response.text
        return int(response.json()["data"]["id"])

    async def seat_ids(self, showtime_id: int) -> list[int]:
        seat_map = await self.admin.data("GET", f"/showtimes/{showtime_id}/seats")
        return [seat["id"] for seat in seat_map["seats"]]


def movie_body(genre_id: int, **changes: Any) -> dict[str, Any]:
    return {
        "title": "X",
        "description": "Synopsis",
        "duration_minutes": 90,
        "poster_url": "https://images.example.com/poster.jpg",
        "genre_ids": [genre_id],
    } | changes


@pytest.fixture
async def catalog(admin: Client) -> Catalog:
    genre = await admin.data("POST", "/genres", json={"name": "Drama"})
    movie = await admin.data(
        "POST",
        "/movies",
        json=movie_body(genre["id"], title="Arrival", duration_minutes=120),
    )
    room = await admin.data(
        "POST",
        "/auditoriums",
        json={"name": "Room 1", "row_count": 2, "seats_per_row": 5},
    )
    return Catalog(admin, genre["id"], movie["id"], room["id"])


def image(kind: str = "PNG", size: tuple[int, int] = (60, 40), **options: Any) -> bytes:
    output = BytesIO()
    Image.new("RGB", size, "red").save(output, format=kind, **options)
    return output.getvalue()


def stored_photos() -> list[str]:
    return [path.name for path in Path(_PHOTOS.name).iterdir()]


def in_hours(hours: float) -> datetime:
    return datetime.now(UTC).replace(microsecond=0) + timedelta(hours=hours)


async def move_to_past(showtime_id: int) -> None:
    """The API cannot create past showtimes, so the tests rewrite the row."""
    async with get_session_factory()() as session:
        await session.execute(
            update(Showtime)
            .where(Showtime.id == showtime_id)
            .values(starts_at=in_hours(-3), ends_at=in_hours(-1))
        )
        await session.commit()


async def reserve(client: Client, showtime_id: int, seat_ids: list[int]) -> Response:
    return await client.call(
        "POST",
        "/reservations",
        json={"showtime_id": showtime_id, "seat_ids": seat_ids},
    )


def assert_error(response: Response, status: int, code: str) -> None:
    assert response.status_code == status, response.text
    body = response.json()
    assert body["success"] is False
    assert body["error"] == code

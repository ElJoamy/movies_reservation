"""Every operation of the contract, called by the wrong person or with bad data."""

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import Response

from src.schemas.docs.openapi import build_openapi
from tests.conftest import (
    PASSWORD,
    Catalog,
    Client,
    ClientFactory,
    in_hours,
    movie_body,
)

API_DOCUMENT = Path(__file__).parents[2] / "docs/API.md"
METHODS = ("get", "post", "put", "patch", "delete")
PUBLIC = {"registerUser", "login", "logout", "refreshSession"}
MISSING_UUID = "05c96350-1b64-43c1-9357-fd3d2875d7ac"
VALUES: list[Any] = [
    None,
    True,
    0,
    -1,
    1.5,
    2**31,
    2**63,
    10**40,
    "",
    "   ",
    "0",
    "-1",
    "NaN",
    "Infinity",
    "1e999",
    "a\x00b",
    "\u200b",
    "Dra\u200bma",
    "\u202eamarD",
    "\ud800",
    "🎬" * 60,
    "x" * 10_000,
    "' OR 1=1; -- ",
    "%_\\",
    "<script>alert(1)</script>",
    "../../etc/passwd",
    "0000-00-00",
    "9999-12-31",
    "9999-12-31T23:59:59-23:59",
    [],
    {},
    [None],
    [[1]],
    [0, -1, 10**40],
    {"$ne": None},
]
RAW_BODIES = [
    b"",
    b"null",
    b"[]",
    b'"text"',
    b"{",
    b"\xff\xfe",
    b"[" * 20_000,
    b'{"a": ' * 5_000,
    b'{"price": NaN, "starts_at": Infinity}',
    b'{"seat_ids": [' + b"9" * 5_000 + b"]}",
]


class Operation:
    def __init__(self, path: str, method: str, spec: dict[str, Any]) -> None:
        self.path = path.removeprefix("/api/v1")
        self.method = method.upper()
        self.id: str = spec["operationId"]
        self.codes = {int(code) for code in spec["responses"]}
        self.has_json = "application/json" in spec.get("requestBody", {}).get(
            "content", {}
        )
        self.has_photo = "requestBody" in spec and not self.has_json
        self.query = [
            item["name"] for item in spec.get("parameters", []) if item["in"] == "query"
        ]

    def url(self, value: str = "1") -> str:
        return re.sub(
            r"\{(\w+)\}",
            lambda match: (
                MISSING_UUID
                if value == "1" and match[1] in {"user_id", "session_id"}
                else value
            ),
            self.path,
        )


@pytest.fixture
def operations(app: FastAPI) -> list[Operation]:
    paths = build_openapi(app)["paths"]
    return [
        Operation(path, method, spec)
        for path, item in paths.items()
        for method, spec in item.items()
        if method in METHODS and path.startswith("/api/v1")
    ]


def _bodies(catalog: Catalog, showtime_id: int, seat_id: int) -> dict[str, Any]:
    """A valid body for each operation that receives JSON."""
    movie = movie_body(catalog.genre_id, year=2016, director="X")
    return {
        "registerUser": {
            "full_name": "Eva",
            "email": "eva@example.com",
            "password": PASSWORD,
        },
        "login": {"email": "eva@example.com", "password": PASSWORD},
        "updateMyProfile": {"full_name": "Eva"},
        "changeMyPassword": {
            "current_password": "Wrong-2580",
            "new_password": "Theater-1470",
        },
        "changeUserRole": {"role": "user"},
        "createGenre": {"name": "Horror"},
        "renameGenre": {"name": "Horror"},
        "createMovie": movie,
        "updateMovie": movie,
        "createAuditorium": {"name": "R", "row_count": 1, "seats_per_row": 1},
        "renameAuditorium": {"name": "R"},
        "createShowtime": {
            "movie_id": catalog.movie_id,
            "auditorium_id": catalog.auditorium_id,
            "starts_at": in_hours(200).isoformat(),
            "price": "10.00",
        },
        "updateShowtime": {"starts_at": in_hours(300).isoformat(), "price": "1.00"},
        "createReservation": {"showtime_id": showtime_id, "seat_ids": [seat_id]},
    }


class Attack:
    """Sends requests and keeps the answers that the contract does not promise."""

    def __init__(self, client: Client) -> None:
        self.client = client
        self.problems: list[str] = []
        self.sent = 0

    async def send(self, operation: Operation, note: object, **options: Any) -> None:
        self.sent += 1
        # Each request comes from another address, to avoid the limit by address.
        number = self.sent
        address = f"10.{number >> 16 & 255}.{number >> 8 & 255}.{number & 255}"
        headers = {"X-Forwarded-For": address} | options.pop("headers", {})
        url = options.pop("url", operation.url())
        response = await self.client.call(
            operation.method, url, headers=headers, **options
        )
        self.check(operation, note, response)

    def check(self, operation: Operation, note: object, response: Response) -> None:
        # 400 is a body that cannot be read, such as JSON with endless nesting.
        known = operation.codes | {400, 404, 405, 422}
        if response.status_code >= 500 or response.status_code not in known:
            self.problems.append(
                f"{operation.id} {str(note)[:80]!a} -> {response.status_code}"
            )


async def test_every_operation_checks_who_calls(
    operations: list[Operation], new_client: ClientFactory, user: Client
) -> None:
    visitor = await new_client(None)
    rows = API_DOCUMENT.read_text(encoding="utf-8").splitlines()
    documented = {
        item.id: next(
            row for row in rows if row.startswith(f"| `{item.method} {item.path}`")
        )
        for item in operations
    }
    problems = []
    admin_only = 0
    for operation in operations:
        if operation.id in PUBLIC:
            continue
        # No body: the access is checked before the data, which would reveal rules.
        response = await visitor.call(operation.method, operation.url())
        if response.status_code != 401:
            problems.append(f"{operation.id} visitor {response.status_code}")

        if "| Admin |" in documented[operation.id]:
            admin_only += 1
            response = await user.call(operation.method, operation.url())
            if response.status_code != 403:
                problems.append(f"{operation.id} user {response.status_code}")

        if operation.method != "GET":
            response = await user.call(
                operation.method, operation.url(), headers={"X-CSRF-Token": "other"}
            )
            if response.status_code != 403:
                problems.append(f"{operation.id} csrf {response.status_code}")
    assert problems == []
    assert admin_only == 19


def _variants(body: dict[str, Any]) -> Iterator[tuple[object, dict[str, Any]]]:
    for name in body:
        yield f"without {name}", {key: body[key] for key in body if key != name}
        for value in VALUES:
            yield (name, value), body | {name: value}
            if isinstance(body[name], list):
                yield (name, [value]), body | {name: [value]}
    yield "extra", body | {"is_admin": True}


async def test_bad_values_never_break_a_body(
    operations: list[Operation], catalog: Catalog, user: Client
) -> None:
    showtime_id = await catalog.showtime()
    seat_id = (await catalog.seat_ids(showtime_id))[0]
    bodies = _bodies(catalog, showtime_id, seat_id)
    with_json = {operation.id: operation for operation in operations}
    assert set(bodies) == {item.id for item in operations if item.has_json}

    attack = Attack(catalog.admin)
    targets = {
        "renameGenre": catalog.genre_id,
        "updateMovie": catalog.movie_id,
        "renameAuditorium": catalog.auditorium_id,
        "updateShowtime": showtime_id,
        "changeUserRole": user.user_id,
    }
    for name, body in bodies.items():
        operation = with_json[name]
        url = operation.url(str(targets.get(name, 1)))
        for note, variant in _variants(body):
            content = json.dumps(variant).encode()
            await attack.send(
                operation,
                note,
                url=url,
                content=content,
                headers={"Content-Type": "application/json"},
            )
        for raw in RAW_BODIES:
            for kind in ("application/json", "text/plain", "multipart/form-data"):
                await attack.send(
                    operation,
                    (kind, raw[:20]),
                    url=url,
                    content=raw,
                    headers={"Content-Type": kind},
                )
    assert attack.problems == []
    assert attack.sent > 1_000


async def test_bad_values_never_break_an_address(
    operations: list[Operation], catalog: Catalog
) -> None:
    attack = Attack(catalog.admin)
    values = [
        "0", "-1", "1.5", "abc", "%00", "%F0%9F%8E%AC", "%ED%A0%80", "%27%20OR%201=1",
        "9" * 40, "x" * 3_000, "%2e%2e%2f%2e%2e%2fetc%2fpasswd", "2147483648", "null",
    ]  # fmt: skip
    for operation in operations:
        if operation.id in {"logout", "refreshSession", "revokeOtherSessions"}:
            continue
        if "{" in operation.path:
            for value in values:
                await attack.send(operation, value, url=operation.url(value))
        for name in operation.query:
            for value in values:
                url = f"{operation.url()}?{name}={value}"
                await attack.send(operation, (name, value), url=url)
            await attack.send(
                operation, (name, "twice"), url=f"{operation.url()}?{name}=1&{name}=2"
            )
    assert attack.problems == []
    assert attack.sent > 300

"""Run every documented Arazzo workflow against the API."""

import re
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import FastAPI

from src.schemas.docs.arazzo import build_arazzo_document
from src.schemas.docs.openapi import build_openapi
from tests.conftest import (
    PASSWORD,
    Catalog,
    Client,
    ClientFactory,
    image,
    registration,
    reserve,
)

LA_PAZ = ZoneInfo("America/La_Paz")
DAY = "2030-05-20"


async def _run(
    app: FastAPI, client: Client, workflow_id: str, inputs: dict[str, Any]
) -> dict[str, Any]:
    """Minimal Arazzo runner for the expressions these workflows use."""
    document = build_arazzo_document("Movies", "1")
    (flow,) = (
        item for item in document["workflows"] if item["workflowId"] == workflow_id
    )
    operations = {
        operation["operationId"]: (method, path)
        for path, methods in build_openapi(app)["paths"].items()
        for method, operation in methods.items()
    }
    outputs: dict[str, dict[str, Any]] = {}

    def evaluate(value: Any) -> Any:
        if isinstance(value, dict):
            return {name: evaluate(item) for name, item in value.items()}
        if isinstance(value, list):
            return [evaluate(item) for item in value]
        if isinstance(value, str) and value.startswith("$inputs."):
            return inputs[value.removeprefix("$inputs.")]
        if match := re.fullmatch(r"\$steps\.(\w+)\.outputs\.(\w+)", str(value)):
            return outputs[match[1]][match[2]]
        return value

    for step in flow["steps"]:
        method, path = operations[step["operationId"]]
        query = {}
        for parameter in step.get("parameters", []):
            value = evaluate(parameter["value"])
            if parameter["in"] == "path":
                path = path.replace(f"{{{parameter['name']}}}", str(value))
            else:
                query[parameter["name"]] = value
        body = step.get("requestBody", {})
        kind = "files" if body.get("contentType") == "multipart/form-data" else "json"
        response = await client.http.request(
            method, path, params=query, **{kind: evaluate(body.get("payload"))}
        )
        status = step["successCriteria"][0]["condition"].rpartition(" ")[2]
        assert str(response.status_code) == status, (step["stepId"], response.text)
        outputs[step["stepId"]] = {}
        for name, expression in step.get("outputs", {}).items():
            value = response.json()
            for part in expression.partition("#/")[2].split("/"):
                value = value[int(part) if part.isdigit() else part]
            outputs[step["stepId"]][name] = value
        if csrf := outputs[step["stepId"]].get("csrfToken"):
            client.http.headers["X-CSRF-Token"] = csrf
    return {name: evaluate(value) for name, value in flow["outputs"].items()}


def _credentials(client: Client) -> dict[str, str]:
    return {"email": client.email, "password": PASSWORD}


async def test_register_and_login(app: FastAPI, anonymous: Client) -> None:
    result = await _run(app, anonymous, "registerAndLogin", registration())

    assert result["role"] == "user"


async def test_keep_and_end_a_session(app: FastAPI, user: Client) -> None:
    await _run(app, user, "keepSession", _credentials(user))

    assert (await user.call("GET", "/users/me")).status_code == 401


async def test_manage_account(app: FastAPI, user: Client) -> None:
    inputs = {
        "full_name": "Ana Rojas Vargas",
        "photo": ("me.png", image(), "image/png"),
        "new_password": "Theater-1470",
    }

    result = await _run(app, user, "manageAccount", _credentials(user) | inputs)

    assert result["fullName"] == "Ana Rojas Vargas"
    assert result["photoUrl"].endswith(f"/users/{user.user_id}/photo")
    assert (await user.login("Theater-1470")).status_code == 200


async def test_close_sessions(
    app: FastAPI, user: Client, new_client: ClientFactory
) -> None:
    phone = await new_client(None)
    phone.email = user.email
    await phone.login()

    result = await _run(app, user, "closeSessions", _credentials(user))

    # The first session of the user is the one that remained.
    assert result == {"otherAddress": "127.0.0.1", "revoked": 1}
    assert (await phone.call("GET", "/users/me")).status_code == 401
    assert (await user.call("GET", "/users/me")).status_code == 200


async def test_choose_a_movie(app: FastAPI, user: Client, catalog: Catalog) -> None:
    showtime_id = await catalog.showtime()

    result = await _run(app, user, "chooseMovie", _credentials(user))

    assert result == {
        "title": "Arrival",
        "showtimeId": showtime_id,
        "availableSeats": 10,
    }


async def test_correct_the_catalog(app: FastAPI, catalog: Catalog) -> None:
    result = await _run(
        app,
        catalog.admin,
        "correctCatalog",
        _credentials(catalog.admin)
        | {
            "search": "Arriv",
            "genre": "Science fiction",
            "director": "Denis Villeneuve",
            "auditorium": "Room 1 - 3D",
        },
    )

    assert result == {"director": "Denis Villeneuve", "auditorium": "Room 1 - 3D"}


async def test_cancel_a_showtime(app: FastAPI, user: Client, catalog: Catalog) -> None:
    showtime_id = await catalog.showtime(datetime(2030, 5, 20, 20, tzinfo=LA_PAZ))
    seats = await catalog.seat_ids(showtime_id)
    await reserve(user, showtime_id, seats[:2])

    result = await _run(
        app,
        catalog.admin,
        "cancelShowtime",
        _credentials(catalog.admin) | {"date": DAY, "price": "50.00"},
    )

    assert result == {"price": "50.00", "reservations": 1, "cancelled": 1}


async def test_undo_a_publication(app: FastAPI, catalog: Catalog) -> None:
    await _run(
        app,
        catalog.admin,
        "undoPublication",
        _credentials(catalog.admin)
        | {
            "showtime_id": await catalog.showtime(),
            "movie_id": catalog.movie_id,
            "auditorium_id": catalog.auditorium_id,
            "genre_id": catalog.genre_id,
        },
    )

    assert (await catalog.admin.data("GET", "/movies"))["items"] == []


async def test_reserve_and_cancel(app: FastAPI, user: Client, catalog: Catalog) -> None:
    await catalog.showtime(datetime(2030, 5, 20, 20, tzinfo=LA_PAZ))
    credentials = _credentials(user)

    reserved = await _run(app, user, "reserveSeats", credentials | {"date": DAY})
    cancelled = await _run(app, user, "cancelUpcomingReservation", credentials)

    assert reserved["total"] == "45.50"
    assert cancelled == {"cancellable": True, "status": "cancelled"}


async def test_publish_showtime(app: FastAPI, admin: Client) -> None:
    result = await _run(
        app,
        admin,
        "publishShowtime",
        _credentials(admin)
        | {
            "genre": "Animation",
            "title": "Paper Boats",
            "description": "Two sisters follow a river to the sea.",
            "poster_url": "https://images.example.com/paper-boats.jpg",
            "duration_minutes": 90,
            "auditorium": "Room 9",
            "starts_at": "2030-05-20T20:00:00-04:00",
            "price": "45.00",
        },
    )

    showtime = await admin.data("GET", f"/showtimes/{result['showtimeId']}")
    assert showtime["capacity"] == 96


async def test_promote_user(
    app: FastAPI, admin: Client, new_client: ClientFactory
) -> None:
    target = await new_client()

    result = await _run(
        app, admin, "promoteUser", _credentials(admin) | {"search": target.email}
    )

    assert result == {"role": "admin"}
    assert (await target.call("GET", "/users")).status_code == 200


async def test_review_sales(app: FastAPI, catalog: Catalog) -> None:
    showtime_id = await catalog.showtime(datetime(2030, 5, 20, 20, tzinfo=LA_PAZ))
    seats = await catalog.seat_ids(showtime_id)
    await reserve(catalog.admin, showtime_id, seats[:2])

    result = await _run(
        app,
        catalog.admin,
        "reviewSales",
        _credentials(catalog.admin) | {"date_from": DAY, "date_to": DAY},
    )

    assert result["revenue"] == "91.00"
    assert result["showtimes"][0]["reserved_seats"] == 2

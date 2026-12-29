"""Attempts to bend the rules of each module, one situation at a time."""

from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
import pytest
from sqlalchemy import delete

from src.config.database import get_session_factory
from src.models.user_models import User
from tests.conftest import (
    PASSWORD,
    Catalog,
    Client,
    ClientFactory,
    assert_error,
    in_hours,
    move_to_past,
    movie_body,
    registration,
    reserve,
)

# --- Accounts ---------------------------------------------------------------


@pytest.mark.parametrize("change", [str.upper, str.title, lambda mail: f" {mail} "])
async def test_an_email_has_one_account_however_it_is_written(
    anonymous: Client, user: Client, change: Any
) -> None:
    body = registration(email=change(user.email))
    response = await anonymous.call("POST", "/auth/register", json=body)
    assert_error(response, 409, "email_taken")


async def test_forged_access_tokens_are_rejected(user: Client, admin: Client) -> None:
    token = user.http.cookies["access_token"]
    claims = jwt.decode(token, options={"verify_signature": False})
    header, payload, signature = token.split(".")
    as_admin = claims | {"sub": admin.user_id}
    key = "another-secret-with-more-than-32-characters"
    forged = {
        "other key": jwt.encode(as_admin, key, "HS256"),
        "no signature": jwt.encode(as_admin, "", "none"),
        "signature of another payload": ".".join(
            [header, jwt.encode(as_admin, key, "HS256").split(".")[1], signature]
        ),
        "cut": f"{header}.{payload}.",
        "text": "admin",
    }
    for name, value in forged.items():
        user.http.cookies.clear()
        user.http.cookies.set("access_token", value)
        response = await user.call("GET", "/users")
        assert response.status_code == 401, name


async def test_the_csrf_token_of_another_user_is_useless(
    user: Client, admin: Client
) -> None:
    user.http.headers["X-CSRF-Token"] = admin.http.headers["X-CSRF-Token"]
    response = await user.call("PATCH", "/users/me", json={"full_name": "Eva"})
    assert_error(response, 403, "csrf_token_invalid")


async def test_a_deleted_user_loses_the_open_session(
    user: Client, catalog: Catalog
) -> None:
    showtime_id = await catalog.showtime()
    seats = await catalog.seat_ids(showtime_id)
    await reserve(user, showtime_id, seats[:3])
    async with get_session_factory()() as session:
        await session.execute(delete(User).where(User.public_id == user.user_id))
        await session.commit()

    for response in (
        await user.call("GET", "/users/me"),
        await reserve(user, showtime_id, seats[3:4]),
        await user.call("POST", "/auth/refresh"),
    ):
        assert response.status_code == 401
    # Nobody remains with those seats, so they are for sale again.
    showtime = await catalog.admin.data("GET", f"/showtimes/{showtime_id}")
    assert showtime["available_seats"] == 10


# --- Catalog ----------------------------------------------------------------


@pytest.mark.parametrize("path", ["/genres", "/auditoriums"])
async def test_names_are_unique_however_they_are_written(
    admin: Client, path: str
) -> None:
    size = {"row_count": 1, "seats_per_row": 1} if path == "/auditoriums" else {}
    method = "PATCH" if path == "/auditoriums" else "PUT"
    first = await admin.data("POST", path, json={"name": "Sala Uno"} | size)
    other = await admin.data("POST", path, json={"name": "Sala Dos"} | size)

    for name in ("Sala Uno", "SALA UNO", "  sala uno  "):
        response = await admin.call("POST", path, json={"name": name} | size)
        assert response.status_code == 409, name
        response = await admin.call(
            method, f"{path}/{other['id']}", json={"name": name}
        )
        assert response.status_code == 409, name
    # Its own name is not a duplicate, also with other capitals.
    for name in ("Sala Uno", "SALA uno"):
        renamed = await admin.data(method, f"{path}/{first['id']}", json={"name": name})
        assert renamed["name"] == name


async def test_hidden_characters_and_booleans_are_rejected(catalog: Catalog) -> None:
    for name in ("\u200b", "Dra\u200bma", "a\x00b", "\u202eamarD", "\u00ad"):
        response = await catalog.admin.call("POST", "/genres", json={"name": name})
        assert_error(response, 422, "validation_error")
    for changes in ({"duration_minutes": True}, {"genre_ids": [True]}):
        body = movie_body(catalog.genre_id, **changes)
        response = await catalog.admin.call("POST", "/movies", json=body)
        assert_error(response, 422, "validation_error")
    valid = movie_body(
        catalog.genre_id, title="Amélie 映画 👨‍👩‍👧", description="One\n\ttwo"
    )
    movie = await catalog.admin.data("POST", "/movies", json=valid)
    assert (movie["title"], movie["description"]) == (
        valid["title"],
        valid["description"],
    )


async def test_search_reads_wildcards_as_text(user: Client, catalog: Catalog) -> None:
    for title in ("100% Wolf", "Under_score"):
        body = movie_body(catalog.genre_id, title=title)
        await catalog.admin.data("POST", "/movies", json=body)

    for search, titles in {
        "%": ["100% Wolf"],
        "_": ["Under_score"],
        "' OR '1'='1": [],
        "\\": [],
        "WOLF": ["100% Wolf"],
    }.items():
        page = await user.data("GET", "/movies", params={"search": search})
        assert [movie["title"] for movie in page["items"]] == titles, search


async def test_a_rejected_change_leaves_the_movie_as_it_was(catalog: Catalog) -> None:
    path = f"/movies/{catalog.movie_id}"
    before = await catalog.admin.data("GET", path)
    showtime_id = await catalog.showtime()

    changes: dict[str, Any] = {"title": "Other", "genre_ids": [999_999]}
    response = await catalog.admin.call("PATCH", path, json=changes)
    assert_error(response, 404, "genre_not_found")
    changes = {"title": "Other", "duration_minutes": 30}
    response = await catalog.admin.call("PATCH", path, json=changes)
    assert_error(response, 409, "movie_duration_locked")

    assert await catalog.admin.data("GET", path) == before
    # Once nothing is pending, the duration can be corrected.
    await catalog.admin.data("POST", f"/showtimes/{showtime_id}/cancel")
    assert (await catalog.admin.data("PATCH", path, json=changes))[
        "duration_minutes"
    ] == 30


# --- Schedule ---------------------------------------------------------------


async def test_the_same_instant_in_another_timezone_overlaps(catalog: Catalog) -> None:
    start = in_hours(48)
    await catalog.showtime(start)
    for hours in (-11, 0, 5.5, 14):
        zone = timezone(timedelta(hours=hours))
        response = await catalog.schedule(start.astimezone(zone))
        assert_error(response, 409, "showtime_overlap")


async def test_a_short_showtime_cannot_hide_inside_a_long_one(catalog: Catalog) -> None:
    long = await catalog.admin.data(
        "POST", "/movies", json=movie_body(catalog.genre_id, duration_minutes=600)
    )
    short = await catalog.admin.data(
        "POST", "/movies", json=movie_body(catalog.genre_id, duration_minutes=1)
    )
    start = in_hours(48)
    catalog.movie_id = long["id"]
    first = await catalog.showtime(start)
    catalog.movie_id = short["id"]
    inside = start + timedelta(hours=5)
    assert_error(await catalog.schedule(inside), 409, "showtime_overlap")

    # A cancelled showtime leaves its place, and the long one no longer fits around.
    await catalog.admin.data("POST", f"/showtimes/{first}/cancel")
    await catalog.showtime(inside)
    catalog.movie_id = long["id"]
    assert_error(await catalog.schedule(start), 409, "showtime_overlap")


async def test_a_showtime_moves_only_to_a_free_place(catalog: Catalog) -> None:
    start = in_hours(48)
    first = await catalog.showtime(start)
    second = await catalog.showtime(start + timedelta(hours=3))

    async def move(showtime_id: int, to: datetime) -> Any:
        body = {"starts_at": to.isoformat()}
        return await catalog.admin.call("PATCH", f"/showtimes/{showtime_id}", json=body)

    # A few minutes later still touches its own old place, which does not count.
    assert (await move(first, start + timedelta(minutes=10))).status_code == 200
    assert_error(await move(second, start), 409, "showtime_overlap")
    assert_error(await move(second, in_hours(-1)), 422, "showtime_too_soon")
    unchanged = await catalog.admin.data("GET", f"/showtimes/{second}")
    assert datetime.fromisoformat(unchanged["starts_at"]) == start + timedelta(hours=3)


async def test_finished_or_cancelled_showtimes_do_not_change(catalog: Catalog) -> None:
    past, cancelled = [await catalog.showtime(in_hours(hours)) for hours in (24, 48)]
    await move_to_past(past)
    await catalog.admin.data("POST", f"/showtimes/{cancelled}/cancel")

    for showtime_id in (past, cancelled):
        path = f"/showtimes/{showtime_id}"
        for response in (
            await catalog.admin.call("PATCH", path, json={"price": "1.00"}),
            await catalog.admin.call(
                "PATCH", path, json={"starts_at": in_hours(90).isoformat()}
            ),
            await catalog.admin.call("POST", f"{path}/cancel"),
        ):
            assert_error(response, 409, "showtime_not_editable")


# --- Reservations -----------------------------------------------------------


async def test_a_reservation_cannot_be_cancelled_twice_or_revived(
    user: Client, catalog: Catalog, new_client: ClientFactory
) -> None:
    showtime_id = await catalog.showtime()
    seats = await catalog.seat_ids(showtime_id)
    mine = (await reserve(user, showtime_id, seats[:2])).json()["data"]["id"]
    path = f"/reservations/{mine}"
    await user.data("POST", f"{path}/cancel")
    other = await new_client()
    assert (await reserve(other, showtime_id, seats[:2])).status_code == 201

    assert_error(
        await user.call("POST", f"{path}/cancel"), 409, "reservation_not_cancellable"
    )
    for method in ("PUT", "PATCH", "DELETE"):
        response = await user.call(method, path, json={"status": "confirmed"})
        assert response.status_code == 405
    assert (await user.data("GET", path))["status"] == "cancelled"
    # The second cancellation did not free the seats of the new owner.
    assert_error(await reserve(user, showtime_id, seats[:1]), 409, "seats_unavailable")


async def test_free_and_expensive_showtimes_add_up(
    user: Client, catalog: Catalog
) -> None:
    for hours, price, total in ((24, "0", "0.00"), (48, "99999.99", "999999.90")):
        showtime_id = (await catalog.schedule(in_hours(hours), price)).json()["data"][
            "id"
        ]
        seats = await catalog.seat_ids(showtime_id)
        response = await reserve(user, showtime_id, seats)
        assert response.json()["data"]["total_amount"] == total
    for price in ("-0.01", "0.001", "100000", "NaN", "Infinity", "1e3000"):
        response = await catalog.schedule(in_hours(72), price)
        assert_error(response, 422, "validation_error")


async def test_each_user_only_reaches_what_is_theirs(
    user: Client, catalog: Catalog, new_client: ClientFactory
) -> None:
    showtime_id = await catalog.showtime()
    seats = await catalog.seat_ids(showtime_id)
    mine = (await reserve(user, showtime_id, seats[:1])).json()["data"]["id"]
    stranger = await new_client()

    for method, path in (
        ("GET", f"/reservations/{mine}"),
        ("POST", f"/reservations/{mine}/cancel"),
        ("GET", f"/users/{user.user_id}/photo"),
    ):
        assert (await stranger.call(method, path)).status_code == 404
    # A filter for another user is not a way in.
    page = await stranger.data("GET", "/reservations", params={"user_id": user.user_id})
    assert page["items"] == []
    assert (await user.data("GET", f"/reservations/{mine}"))["status"] == "confirmed"


# --- Lists and reports ------------------------------------------------------


async def test_pages_after_the_last_one_are_empty(
    user: Client, catalog: Catalog
) -> None:
    await catalog.showtime()
    for path in ("/movies", "/showtimes", "/reservations"):
        page = await user.data("GET", path, params={"page": 100_000})
        assert page["items"] == []
    for params in ({"page": 0}, {"page": 100_001}, {"page_size": 101}):
        response = await user.call("GET", "/movies", params=params)
        assert_error(response, 422, "validation_error")


async def test_reports_do_not_count_what_was_undone(
    user: Client, catalog: Catalog, new_client: ClientFactory
) -> None:
    kept, cancelled = [await catalog.showtime(in_hours(hours)) for hours in (24, 48)]
    seats = await catalog.seat_ids(kept)
    await reserve(user, kept, seats[:2])
    undone = (await reserve(await new_client(), kept, seats[2:5])).json()["data"]
    await reserve(user, cancelled, seats[:4])
    await catalog.admin.data("PATCH", f"/showtimes/{kept}", json={"price": "500"})
    await catalog.admin.data("POST", f"/showtimes/{cancelled}/cancel")
    # Only its owner can cancel it, not even an admin.
    path = f"/reservations/{undone['id']}/cancel"
    assert (await catalog.admin.call("POST", path)).status_code == 404

    period = {
        "date_from": in_hours(0).date().isoformat(),
        "date_to": in_hours(96).date().isoformat(),
    }
    report = await catalog.admin.data("GET", "/reports/revenue", params=period)
    # Two and three seats at the price of the purchase.
    assert (report["reserved_seats"], report["revenue"]) == (5, "227.50")
    assert PASSWORD not in str(report)

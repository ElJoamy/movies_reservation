"""One customer from sign-up to the ticket, and every way to invent a showtime."""

from datetime import datetime, timedelta
from typing import Any

import pytest

from src.config.settings import get_cinema_settings
from tests.conftest import (
    Catalog,
    Client,
    assert_error,
    in_hours,
    move_to_past,
    registration,
    reserve,
)

UNKNOWN = 999_999


def _day(instant: datetime) -> str:
    return instant.astimezone(get_cinema_settings().zone).date().isoformat()


async def _offered(client: Client, day: str) -> dict[int, list[int]]:
    """Showtimes of each movie on the billboard of a day."""
    billboard = await client.data("GET", "/billboard", params={"date": day})
    return {
        movie["id"]: [slot["id"] for slot in movie["showtimes"]]
        for movie in billboard["movies"]
    }


async def _tickets(client: Client) -> int:
    page = await client.data("GET", "/reservations")
    return int(page["meta"]["total_items"])


async def test_from_sign_up_to_the_ticket(anonymous: Client, catalog: Catalog) -> None:
    start = in_hours(48)
    showtime_id = await catalog.showtime(start)
    account = registration()
    credentials = {key: account[key] for key in ("email", "password")}

    # Without an account there is nothing to see or reserve.
    assert_error(await anonymous.call("GET", "/billboard"), 401, "not_authenticated")
    assert_error(await reserve(anonymous, showtime_id, [1]), 401, "not_authenticated")

    await anonymous.data("POST", "/auth/register", json=account)
    anonymous.use_csrf(await anonymous.call("POST", "/auth/login", json=credentials))

    # The movie is offered on its day and on no other.
    assert await _offered(anonymous, _day(start)) == {catalog.movie_id: [showtime_id]}
    for days in (-30, -3, 3, 365):
        assert await _offered(anonymous, _day(start + timedelta(days=days))) == {}

    seats = await catalog.seat_ids(showtime_id)
    ticket = (await reserve(anonymous, showtime_id, seats[:2])).json()["data"]
    assert ticket["showtime"]["id"] == showtime_id
    assert datetime.fromisoformat(ticket["showtime"]["starts_at"]) == start
    assert ticket["showtime"]["movie"]["id"] == catalog.movie_id
    assert ticket["total_amount"] == "91.00"
    assert await _tickets(anonymous) == 1


@pytest.mark.parametrize(
    "extra",
    [
        {"starts_at": "2031-01-01T20:00:00Z"},
        {"ends_at": "2031-01-01T22:00:00Z"},
        {"date": "2031-01-01"},
        {"movie_id": 1},
        {"auditorium_id": 1},
        {"price": "0.01"},
        {"total_amount": "0.01"},
        {"status": "confirmed"},
        {"user_id": "05c96350-1b64-43c1-9357-fd3d2875d7ac"},
    ],
    ids=lambda extra: next(iter(extra)),
)
async def test_the_customer_cannot_choose_the_date_or_the_price(
    user: Client, catalog: Catalog, extra: dict[str, Any]
) -> None:
    showtime_id = await catalog.showtime()
    seats = await catalog.seat_ids(showtime_id)
    body = {"showtime_id": showtime_id, "seat_ids": seats[:1]} | extra

    response = await user.call("POST", "/reservations", json=body)

    assert_error(response, 422, "validation_error")
    assert await _tickets(user) == 0


@pytest.mark.parametrize("showtime_id", [UNKNOWN, 0, -1, "2031-01-01", None, 1.5])
async def test_invented_showtimes_are_rejected(
    user: Client, catalog: Catalog, showtime_id: Any
) -> None:
    seats = await catalog.seat_ids(await catalog.showtime())

    response = await reserve(user, showtime_id, seats[:1])

    if showtime_id == UNKNOWN:
        assert_error(response, 404, "showtime_not_found")
    else:
        assert_error(response, 422, "validation_error")
    assert await _tickets(user) == 0


async def test_showtimes_that_stopped_being_available(
    user: Client, catalog: Catalog
) -> None:
    past, cancelled, deleted = [
        await catalog.showtime(in_hours(hours)) for hours in (24, 48, 72)
    ]
    # The customer still has the page with the three showtimes open.
    seats = await catalog.seat_ids(past)
    await move_to_past(past)
    await catalog.admin.data("POST", f"/showtimes/{cancelled}/cancel")
    await catalog.admin.call("DELETE", f"/showtimes/{deleted}")

    for showtime_id, status, code in (
        (past, 409, "showtime_not_bookable"),
        (cancelled, 409, "showtime_not_bookable"),
        (deleted, 404, "showtime_not_found"),
    ):
        assert_error(await reserve(user, showtime_id, seats[:1]), status, code)

    for showtime_id in (cancelled, deleted):
        for hours in (48, 72):
            offered = await _offered(user, _day(in_hours(hours)))
            assert [showtime_id] not in offered.values()
    # What already started stays on the billboard of its day, marked as closed.
    started = await user.data("GET", f"/showtimes/{past}")
    assert (started["status"], started["bookable"]) == ("scheduled", False)
    seat_map = await user.data("GET", f"/showtimes/{past}/seats")
    assert not any(seat["available"] for seat in seat_map["seats"])
    assert (await user.data("GET", f"/showtimes/{cancelled}"))["bookable"] is False
    assert await _tickets(user) == 0


async def test_seats_of_another_room_are_rejected(
    user: Client, catalog: Catalog
) -> None:
    showtime_id = await catalog.showtime()
    seats = await catalog.seat_ids(showtime_id)
    room = {"name": "Other", "row_count": 1, "seats_per_row": 2}
    other = await catalog.admin.data("POST", "/auditoriums", json=room)
    catalog.auditorium_id = other["id"]
    foreign = await catalog.seat_ids(await catalog.showtime())

    for chosen in ([foreign[0]], [seats[0], foreign[0]], [UNKNOWN]):
        response = await reserve(user, showtime_id, chosen)
        assert_error(response, 404, "seat_not_found")
    assert await _tickets(user) == 0


async def test_a_customer_cannot_create_or_move_showtimes(
    user: Client, catalog: Catalog
) -> None:
    start = in_hours(48)
    showtime_id = await catalog.showtime(start)
    invented = {
        "movie_id": catalog.movie_id,
        "auditorium_id": catalog.auditorium_id,
        "starts_at": in_hours(100).isoformat(),
        "price": "1.00",
    }
    path = f"/showtimes/{showtime_id}"

    for response in (
        await user.call("POST", "/showtimes", json=invented),
        await user.call("PATCH", path, json={"starts_at": invented["starts_at"]}),
        await user.call("PATCH", path, json={"price": "1.00"}),
        await user.call("DELETE", path),
    ):
        assert_error(response, 403, "admin_required")

    showtime = await user.data("GET", path)
    assert datetime.fromisoformat(showtime["starts_at"]) == start
    assert showtime["price"] == "45.50"
    assert showtime["bookable"] is True


@pytest.mark.parametrize(
    "start", [1_893_456_000, "1893456000", "2030-02-30T20:00:00Z", "2030-05-20T20:00"]
)
async def test_showtimes_need_a_real_date(catalog: Catalog, start: Any) -> None:
    body = {
        "movie_id": catalog.movie_id,
        "auditorium_id": catalog.auditorium_id,
        "starts_at": start,
        "price": "45.00",
    }
    response = await catalog.admin.call("POST", "/showtimes", json=body)
    assert_error(response, 422, "validation_error")


@pytest.mark.parametrize(
    "day", ["2026-02-30", "2026-13-01", "tomorrow", "0", "1893456000", ""]
)
async def test_impossible_days_have_no_billboard(user: Client, day: str) -> None:
    response = await user.call("GET", "/billboard", params={"date": day})
    assert_error(response, 422, "validation_error")

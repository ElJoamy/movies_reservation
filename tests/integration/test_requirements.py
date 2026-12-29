"""The requirements of docs/PRD.md, tested as the people of a cinema use them.

The other modules test each endpoint. Here every test follows one requirement from
the request to what other users see afterwards.
"""

import asyncio
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from src.models.user_models import Role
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

LA_PAZ = ZoneInfo("America/La_Paz")


async def _free_seats(client: Client, showtime_id: int) -> list[str]:
    seat_map = await client.data("GET", f"/showtimes/{showtime_id}/seats")
    free = [seat["label"] for seat in seat_map["seats"] if seat["available"]]
    assert seat_map["available_seats"] == len(free)
    return free


async def test_a1_a_visitor_signs_up_logs_in_and_books(
    anonymous: Client, catalog: Catalog
) -> None:
    showtime_id = await catalog.showtime()
    seats = await catalog.seat_ids(showtime_id)
    assert_error(
        await reserve(anonymous, showtime_id, seats[:1]), 401, "not_authenticated"
    )

    body = registration()
    account = await anonymous.data("POST", "/auth/register", json=body)
    anonymous.email = body["email"]
    login = await anonymous.login(PASSWORD)

    assert account["role"] == "user"
    assert login.status_code == 200
    assert (await reserve(anonymous, showtime_id, seats[:1])).status_code == 201


async def test_a3_a_promoted_user_manages_until_demoted(
    user: Client, admin: Client
) -> None:
    role = f"/users/{user.user_id}/role"
    genre = {"name": "Noir"}
    assert_error(await user.call("POST", "/genres", json=genre), 403, "admin_required")

    await admin.data("PATCH", role, json={"role": "admin"})
    assert (await user.call("POST", "/genres", json=genre)).status_code == 201

    await admin.data("PATCH", role, json={"role": "user"})
    assert_error(
        await user.call("POST", "/genres", json={"name": "War"}), 403, "admin_required"
    )


@pytest.mark.parametrize(
    "path",
    [
        "/admin/reservations",
        "/reports/revenue?date_from=2030-05-20&date_to=2030-05-20",
        "/reports/showtimes?date_from=2030-05-20&date_to=2030-05-20",
        "/users",
    ],
)
async def test_a4_users_cannot_see_the_business(user: Client, path: str) -> None:
    assert_error(await user.call("GET", path), 403, "admin_required")


@pytest.mark.parametrize("field", ["title", "description", "poster_url", "genre_ids"])
async def test_m2_m3_a_movie_needs_its_data(catalog: Catalog, field: str) -> None:
    body = movie_body(catalog.genre_id)
    del body[field]

    created = await catalog.admin.call("POST", "/movies", json=body)
    emptied = await catalog.admin.call(
        "PATCH", f"/movies/{catalog.movie_id}", json={field: None}
    )

    assert_error(created, 422, "validation_error")
    assert [issue["field"] for issue in created.json()["details"]] == [field]
    assert_error(emptied, 422, "validation_error")


async def test_r1_the_billboard_shows_what_admins_publish(
    user: Client, catalog: Catalog
) -> None:
    admin = catalog.admin
    day = datetime(2030, 5, 20, tzinfo=LA_PAZ)
    other = await admin.data(
        "POST", "/movies", json=movie_body(catalog.genre_id, title="Zodiac")
    )
    late = await catalog.showtime(day.replace(hour=23, minute=30))
    early = await catalog.showtime(day.replace(hour=0))
    await catalog.showtime(day.replace(hour=15) + timedelta(days=1))
    catalog.movie_id = other["id"]
    matinee = await catalog.showtime(day.replace(hour=10))

    billboard = await user.data("GET", "/billboard", params={"date": "2030-05-20"})

    assert [
        (entry["title"], [slot["id"] for slot in entry["showtimes"]])
        for entry in billboard["movies"]
    ] == [("Arrival", [early, late]), ("Zodiac", [matinee])]
    assert billboard["movies"][0]["genres"][0]["name"] == "Drama"


async def test_r2_r3_a_seat_passes_from_one_customer_to_another(
    user: Client, new_client: ClientFactory, catalog: Catalog
) -> None:
    other = await new_client()
    showtime_id = await catalog.showtime()
    ids = await catalog.seat_ids(showtime_id)

    first = (await reserve(user, showtime_id, ids[:2])).json()["data"]
    assert await _free_seats(other, showtime_id) == [
        *("A3", "A4", "A5"),
        *("B1", "B2", "B3", "B4", "B5"),
    ]
    assert_error(await reserve(other, showtime_id, ids[1:3]), 409, "seats_unavailable")

    await user.data("POST", f"/reservations/{first['id']}/cancel")
    second = await reserve(other, showtime_id, ids[1:3])

    assert second.status_code == 201
    assert "A1" in await _free_seats(user, showtime_id)
    assert_error(
        await user.call("POST", f"/reservations/{first['id']}/cancel"),
        409,
        "reservation_not_cancellable",
    )
    # The repeated cancellation did not release the seats of the new owner.
    assert "A2" not in await _free_seats(user, showtime_id)
    mine = await user.data("GET", "/reservations")
    assert [(item["id"], item["status"]) for item in mine["items"]] == [
        (first["id"], "cancelled")
    ]


async def test_r4_the_day_adds_up_for_the_admin(
    user: Client, new_client: ClientFactory, catalog: Catalog
) -> None:
    admin, other = catalog.admin, await new_client()
    showtime_id = await catalog.showtime()
    ids = await catalog.seat_ids(showtime_id)
    path = f"/showtimes/{showtime_id}"

    await reserve(user, showtime_id, ids[:3])
    await admin.data("PATCH", path, json={"price": "60.00"})
    await reserve(other, showtime_id, ids[3:5])
    dropped = (await reserve(other, showtime_id, ids[5:9])).json()["data"]
    await other.data("POST", f"/reservations/{dropped['id']}/cancel")
    # Sales still count once the showtime has been shown.
    await move_to_past(showtime_id)

    start = (await admin.data("GET", path))["starts_at"]
    day = datetime.fromisoformat(start).astimezone(LA_PAZ).date().isoformat()
    params = {"date_from": day, "date_to": day}
    revenue = await admin.data("GET", "/reports/revenue", params=params)
    (row,) = (await admin.data("GET", "/reports/showtimes", params=params))["items"]
    sales = await admin.data(
        "GET", "/admin/reservations", params={"showtime_id": showtime_id}
    )

    confirmed = [item for item in sales["items"] if item["status"] == "confirmed"]
    assert sales["meta"]["total_items"] == 3
    assert {item["user"]["email"] for item in sales["items"]} == {
        user.email,
        other.email,
    }
    # Three seats at 45.50 and two at 60.00.
    assert sum(float(item["total_amount"]) for item in confirmed) == 256.5
    for report in (revenue, row):
        assert report["revenue"] == "256.50"
        assert report["capacity"] == 10
        assert report["reserved_seats"] == 5
        assert report["occupancy_rate"] == 0.5


async def test_carts_that_share_seats_never_oversell(
    new_client: ClientFactory, catalog: Catalog
) -> None:
    showtime_id = await catalog.showtime()
    ids = await catalog.seat_ids(showtime_id)
    customers = [await new_client() for _ in range(4)]
    # Neighbouring carts share two seats, some in the opposite order.
    carts = [[ids[(start + step) % 10] for step in range(3)] for start in range(10)]
    carts = [cart[::-1] if index % 2 else cart for index, cart in enumerate(carts)]

    responses = await asyncio.gather(
        *(
            reserve(customer, showtime_id, cart)
            for customer in customers
            for cart in carts
        )
    )

    sold = [
        seat["label"]
        for response in responses
        if response.status_code == 201
        for seat in response.json()["data"]["seats"]
    ]
    assert {response.status_code for response in responses} == {201, 409}
    assert len(sold) == len(set(sold))
    assert len(await _free_seats(customers[0], showtime_id)) == 10 - len(sold)


async def test_nobody_keeps_a_seat_of_a_showtime_cancelled_meanwhile(
    user: Client, catalog: Catalog
) -> None:
    showtime_id = await catalog.showtime()
    ids = await catalog.seat_ids(showtime_id)
    held = (await reserve(user, showtime_id, ids[:1])).json()["data"]

    responses = await asyncio.gather(
        *(reserve(user, showtime_id, [seat]) for seat in ids[1:5]),
        catalog.admin.call("POST", f"/showtimes/{showtime_id}/cancel"),
        user.call("POST", f"/reservations/{held['id']}/cancel"),
        *(reserve(user, showtime_id, [seat]) for seat in ids[5:]),
    )

    assert {response.status_code for response in responses} <= {200, 201, 409}
    assert responses[4].status_code == 200
    active = await user.data("GET", "/reservations", params={"status": "confirmed"})
    assert active["items"] == []


async def test_scheduling_never_uses_a_deleted_or_changed_movie(
    catalog: Catalog,
) -> None:
    admin, path = catalog.admin, f"/movies/{catalog.movie_id}"

    scheduled, changed, deleted = await asyncio.gather(
        catalog.schedule(in_hours(48)),
        admin.call("PATCH", path, json={"duration_minutes": 200}),
        admin.call("DELETE", path),
    )

    assert {scheduled.status_code, changed.status_code, deleted.status_code} <= {
        *(200, 201, 204),
        *(404, 409),
    }
    # Either the movie or the showtime survives, never a showtime without movie.
    assert scheduled.is_success != deleted.is_success
    if scheduled.is_success:
        showtime = scheduled.json()["data"]
        length = datetime.fromisoformat(showtime["ends_at"]) - datetime.fromisoformat(
            showtime["starts_at"]
        )
        movie = await admin.data("GET", path)
        assert length == timedelta(minutes=movie["duration_minutes"])


@pytest.mark.parametrize(
    "path",
    [
        "/billboard?date={0}",
        "/showtimes?date={0}",
        "/reports/revenue?date_from={0}&date_to={0}",
        "/reports/showtimes?date_from={0}&date_to={0}",
    ],
)
async def test_impossible_days_are_rejected(admin: Client, path: str) -> None:
    for day in ("0001-01-01", "9999-12-31"):
        response = await admin.call("GET", path.format(day))
        assert_error(response, 422, "validation_error")
    for day in ("1900-01-01", "2100-12-31"):
        assert (await admin.call("GET", path.format(day))).status_code == 200


async def test_impossible_starts_are_rejected(catalog: Catalog) -> None:
    showtime_id = await catalog.showtime()
    for start in ("9999-12-31T23:59:00-04:00", "0001-01-01T00:00:00+14:00"):
        assert_error(
            await catalog.schedule(datetime.fromisoformat(start)),
            422,
            "validation_error",
        )
        assert_error(
            await catalog.admin.call(
                "PATCH", f"/showtimes/{showtime_id}", json={"starts_at": start}
            ),
            422,
            "validation_error",
        )


async def test_two_rooms_show_at_the_same_time(
    new_client: ClientFactory, catalog: Catalog
) -> None:
    """Seats and schedules belong to one room."""
    admin = catalog.admin
    starts_at = in_hours(48)
    first = await catalog.showtime(starts_at)
    room = await admin.data(
        "POST",
        "/auditoriums",
        json={"name": "Room 2", "row_count": 1, "seats_per_row": 2},
    )
    catalog.auditorium_id = room["id"]
    second = await catalog.showtime(starts_at)
    customer = await new_client(Role.USER)
    seats = await catalog.seat_ids(second)

    assert_error(await reserve(customer, first, seats), 404, "seat_not_found")
    assert (await reserve(customer, second, seats)).status_code == 201
    assert await _free_seats(customer, second) == []
    assert len(await _free_seats(customer, first)) == 10

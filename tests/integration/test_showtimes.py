import asyncio
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from tests.conftest import (
    Catalog,
    Client,
    assert_error,
    in_hours,
    move_to_past,
    reserve,
)

LA_PAZ = ZoneInfo("America/La_Paz")


async def test_create_computes_the_end_and_returns_utc(catalog: Catalog) -> None:
    starts_at = datetime(2030, 5, 20, 22, 30, tzinfo=LA_PAZ)

    response = await catalog.schedule(starts_at)

    showtime = response.json()["data"]
    assert response.status_code == 201
    assert showtime["starts_at"] == "2030-05-21T02:30:00Z"
    assert showtime["ends_at"] == "2030-05-21T04:30:00Z"
    assert showtime["price"] == "45.50"
    assert showtime["capacity"] == showtime["available_seats"] == 10


async def test_create_validation(catalog: Catalog) -> None:
    base: dict[str, object] = {
        "movie_id": catalog.movie_id,
        "auditorium_id": catalog.auditorium_id,
        "starts_at": in_hours(48).isoformat(),
        "price": "10.00",
    }
    cases: list[tuple[dict[str, object], int, str]] = [
        ({"starts_at": "2030-05-20T20:00:00"}, 422, "validation_error"),
        ({"price": "-1"}, 422, "validation_error"),
        ({"price": "1.999"}, 422, "validation_error"),
        ({"starts_at": in_hours(0.4).isoformat()}, 422, "showtime_too_soon"),
        ({"starts_at": in_hours(-5).isoformat()}, 422, "showtime_too_soon"),
        ({"movie_id": 999999}, 404, "movie_not_found"),
        ({"auditorium_id": 999999}, 404, "auditorium_not_found"),
    ]

    for changes, status, code in cases:
        response = await catalog.admin.call("POST", "/showtimes", json=base | changes)
        assert_error(response, status, code)


async def test_overlaps_include_the_cleaning_time(catalog: Catalog) -> None:
    first = in_hours(48)
    await catalog.showtime(first)
    # 120 minutes of movie and 15 of cleaning.
    gap = timedelta(minutes=135)
    minute = timedelta(minutes=1)

    for starts_at in (first, first + gap - minute, first - gap + minute):
        assert_error(await catalog.schedule(starts_at), 409, "showtime_overlap")
    for starts_at in (first + gap, first - gap):
        assert (await catalog.schedule(starts_at)).status_code == 201


async def test_parallel_scheduling_creates_one_showtime(catalog: Catalog) -> None:
    starts_at = in_hours(48)

    responses = await asyncio.gather(*(catalog.schedule(starts_at) for _ in range(6)))

    assert sorted(item.status_code for item in responses) == [201, *[409] * 5]


async def test_billboard_groups_by_cinema_day(user: Client, catalog: Catalog) -> None:
    late = datetime(2030, 5, 20, 23, 30, tzinfo=LA_PAZ)
    early = datetime(2030, 5, 20, 0, 0, tzinfo=LA_PAZ)
    next_day = datetime(2030, 5, 21, 10, 0, tzinfo=LA_PAZ)
    ids = [await catalog.showtime(item) for item in (late, early, next_day)]
    seats = await catalog.seat_ids(ids[0])
    await reserve(user, ids[0], seats[:3])

    billboard = await user.data("GET", "/billboard", params={"date": "2030-05-20"})

    assert billboard["timezone"] == "America/La_Paz"
    (movie,) = billboard["movies"]
    assert movie["genres"][0]["name"] == "Drama"
    assert [(item["id"], item["available_seats"]) for item in movie["showtimes"]] == [
        (ids[1], 10),
        (ids[0], 7),
    ]
    today = await user.data("GET", "/billboard")
    assert today["date"] == datetime.now(LA_PAZ).date().isoformat()
    assert today["movies"] == []


async def test_billboard_hides_cancelled_but_the_list_keeps_them(
    catalog: Catalog,
) -> None:
    showtime_id = await catalog.showtime(datetime(2030, 5, 20, 20, tzinfo=LA_PAZ))
    await catalog.admin.data("POST", f"/showtimes/{showtime_id}/cancel")
    params = {"date": "2030-05-20", "movie_id": catalog.movie_id}

    billboard = await catalog.admin.data("GET", "/billboard", params=params)
    listed = await catalog.admin.data("GET", "/showtimes", params=params)

    assert billboard["movies"] == []
    assert [item["status"] for item in listed["items"]] == ["cancelled"]


async def test_seat_map_marks_reserved_seats(user: Client, catalog: Catalog) -> None:
    showtime_id = await catalog.showtime()
    seats = await catalog.seat_ids(showtime_id)
    await reserve(user, showtime_id, [seats[1]])

    seat_map = await user.data("GET", f"/showtimes/{showtime_id}/seats")

    labels = [seat["label"] for seat in seat_map["seats"]]
    assert labels == ["A1", "A2", "A3", "A4", "A5", "B1", "B2", "B3", "B4", "B5"]
    assert seat_map["available_seats"] == 9
    taken = [seat["label"] for seat in seat_map["seats"] if not seat["available"]]
    assert taken == ["A2"]


async def test_seats_of_past_showtimes_are_not_available(catalog: Catalog) -> None:
    showtime_id = await catalog.showtime()
    await move_to_past(showtime_id)

    seat_map = await catalog.admin.data("GET", f"/showtimes/{showtime_id}/seats")

    assert not any(seat["available"] for seat in seat_map["seats"])


async def test_update_moves_and_reprices(catalog: Catalog) -> None:
    showtime_id = await catalog.showtime(in_hours(48))
    await catalog.showtime(in_hours(72))
    path = f"/showtimes/{showtime_id}"
    # Overlapping only itself is allowed.
    target = in_hours(49)

    moved = await catalog.admin.data(
        "PATCH", path, json={"starts_at": target.isoformat(), "price": "60"}
    )

    assert datetime.fromisoformat(moved["starts_at"]) == target
    assert datetime.fromisoformat(moved["ends_at"]) == target + timedelta(hours=2)
    assert moved["price"] == "60.00"
    response = await catalog.admin.call(
        "PATCH", path, json={"starts_at": in_hours(72).isoformat()}
    )
    assert_error(response, 409, "showtime_overlap")


async def test_reservations_lock_the_start_and_keep_their_price(
    user: Client, catalog: Catalog
) -> None:
    showtime_id = await catalog.showtime()
    seats = await catalog.seat_ids(showtime_id)
    reservation = (await reserve(user, showtime_id, seats[:2])).json()["data"]
    path = f"/showtimes/{showtime_id}"

    moved = await catalog.admin.call(
        "PATCH", path, json={"starts_at": in_hours(60).isoformat()}
    )
    await catalog.admin.data("PATCH", path, json={"price": "99"})

    assert_error(moved, 409, "showtime_has_reservations")
    assert_error(
        await catalog.admin.call("DELETE", path), 409, "showtime_has_reservations"
    )
    current = await user.data("GET", f"/reservations/{reservation['id']}")
    assert current["total_amount"] == "91.00"


async def test_cancel_showtime_cancels_its_reservations(
    user: Client, catalog: Catalog
) -> None:
    starts_at = in_hours(48)
    showtime_id = await catalog.showtime(starts_at)
    seats = await catalog.seat_ids(showtime_id)
    reservation = (await reserve(user, showtime_id, seats[:2])).json()["data"]
    path = f"/showtimes/{showtime_id}"

    result = await catalog.admin.data("POST", f"{path}/cancel")

    assert result == {"showtime_id": showtime_id, "cancelled_reservations": 1}
    current = await user.data("GET", f"/reservations/{reservation['id']}")
    assert current["status"] == "cancelled"
    assert len(current["seats"]) == 2
    assert_error(
        await reserve(user, showtime_id, seats[:1]), 409, "showtime_not_bookable"
    )
    for method, target, body in (
        ("POST", f"{path}/cancel", None),
        ("PATCH", path, {"price": "1"}),
    ):
        response = await catalog.admin.call(method, target, json=body)
        assert_error(response, 409, "showtime_not_editable")
    assert (await catalog.schedule(starts_at)).status_code == 201


async def test_delete_and_missing_showtimes(catalog: Catalog) -> None:
    showtime_id = await catalog.showtime()
    path = f"/showtimes/{showtime_id}"

    assert (await catalog.admin.call("DELETE", path)).status_code == 204
    for method, target, body in (
        ("GET", path, None),
        ("GET", f"{path}/seats", None),
        ("PATCH", path, {"price": "1"}),
        ("POST", f"{path}/cancel", None),
        ("DELETE", path, None),
    ):
        response = await catalog.admin.call(method, target, json=body)
        assert_error(response, 404, "showtime_not_found")

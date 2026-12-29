"""Several people using the cinema at the same time."""

import asyncio
from collections import Counter
from decimal import Decimal
from typing import Any

import pytest
from httpx import Response

from tests.conftest import (
    Catalog,
    Client,
    ClientFactory,
    assert_error,
    in_hours,
    registration,
    reserve,
)

ROUNDS = 5


async def _crowd(new_client: ClientFactory, size: int) -> list[Client]:
    return [await new_client() for _ in range(size)]


def _codes(responses: list[Response]) -> Counter[int]:
    return Counter(response.status_code for response in responses)


async def _confirmed(client: Client) -> list[dict[str, Any]]:
    page = await client.data(
        "GET", "/reservations", params={"status": "confirmed", "page_size": 100}
    )
    return list(page["items"])


async def _holders(catalog: Catalog, showtime_id: int) -> list[int]:
    """Seats of the confirmed reservations; a repeated one is a double sale."""
    page = await catalog.admin.data(
        "GET",
        "/admin/reservations",
        params={"showtime_id": showtime_id, "status": "confirmed", "page_size": 100},
    )
    return [seat["seat_id"] for item in page["items"] for seat in item["seats"]]


async def _assert_consistent(catalog: Catalog, showtime_id: int) -> list[int]:
    """Reservations, seat map and availability tell the same story."""
    held = await _holders(catalog, showtime_id)
    seat_map = await catalog.admin.data("GET", f"/showtimes/{showtime_id}/seats")
    showtime = await catalog.admin.data("GET", f"/showtimes/{showtime_id}")
    assert len(held) == len(set(held))
    taken = [seat["id"] for seat in seat_map["seats"] if not seat["available"]]
    assert sorted(held) == sorted(taken)
    assert showtime["available_seats"] == showtime["capacity"] - len(held)
    return held


async def test_twenty_people_want_the_same_seat(
    catalog: Catalog, new_client: ClientFactory
) -> None:
    showtime_id = await catalog.showtime()
    seat, other, *_ = await catalog.seat_ids(showtime_id)
    people = await _crowd(new_client, 20)

    responses = await asyncio.gather(
        *(reserve(person, showtime_id, [seat]) for person in people)
    )

    assert _codes(responses) == {201: 1, 409: 19}
    for person, response in zip(people, responses, strict=True):
        if response.status_code == 409:
            assert_error(response, 409, "seats_unavailable")
            assert response.json()["message"] == "Seats already reserved: A1"
            assert await _confirmed(person) == []
        else:
            (own,) = await _confirmed(person)
            assert [item["seat_id"] for item in own["seats"]] == [seat]
    assert await _assert_consistent(catalog, showtime_id) == [seat]

    # Losing one seat does not prevent taking another.
    loser = people[[item.status_code for item in responses].index(409)]
    assert (await reserve(loser, showtime_id, [other])).status_code == 201


async def test_people_look_for_another_seat_until_the_room_is_full(
    catalog: Catalog, new_client: ClientFactory
) -> None:
    showtime_id = await catalog.showtime()
    people = await _crowd(new_client, 15)

    async def insist(person: Client) -> bool:
        while True:
            seat_map = await person.data("GET", f"/showtimes/{showtime_id}/seats")
            free = [seat["id"] for seat in seat_map["seats"] if seat["available"]]
            if not free:
                return False
            response = await reserve(person, showtime_id, free[:1])
            if response.status_code == 201:
                return True
            assert_error(response, 409, "seats_unavailable")

    seated = await asyncio.gather(*(insist(person) for person in people))

    assert Counter(seated) == {True: 10, False: 5}
    assert len(await _assert_consistent(catalog, showtime_id)) == 10
    for person, has_seat in zip(people, seated, strict=True):
        assert len(await _confirmed(person)) == has_seat


async def test_a_repeated_click_reserves_once(user: Client, catalog: Catalog) -> None:
    showtime_id = await catalog.showtime()
    seats = await catalog.seat_ids(showtime_id)

    responses = await asyncio.gather(
        *(reserve(user, showtime_id, seats[:2]) for _ in range(8))
    )

    assert _codes(responses) == {201: 1, 409: 7}
    assert len(await _confirmed(user)) == 1
    await _assert_consistent(catalog, showtime_id)


async def test_groups_with_crossed_seats_never_block_each_other(
    catalog: Catalog, new_client: ClientFactory
) -> None:
    showtime_id = await catalog.showtime()
    seats = await catalog.seat_ids(showtime_id)
    people = await _crowd(new_client, 10)
    # Each group shares a seat with the next one, and half ask in reverse order.
    groups = [[seats[i], seats[(i + 1) % 10]] for i in range(10)]

    responses = await asyncio.gather(
        *(
            reserve(person, showtime_id, group[:: -1 if index % 2 else 1])
            for index, (person, group) in enumerate(zip(people, groups, strict=True))
        )
    )

    codes = _codes(responses)
    assert set(codes) == {201, 409}
    held = await _assert_consistent(catalog, showtime_id)
    assert len(held) == 2 * codes[201]
    # Whoever lost, lost to somebody: no pair of seats remains free without a reason.
    for response, group in zip(responses, groups, strict=True):
        assert (response.status_code == 201) or set(group) & set(held)


async def test_one_seat_is_sold_once_in_each_showtime(
    catalog: Catalog, new_client: ClientFactory
) -> None:
    showtimes = [await catalog.showtime(in_hours(hours)) for hours in (24, 48, 72)]
    seat = (await catalog.seat_ids(showtimes[0]))[0]
    people = await _crowd(new_client, 6)

    responses = await asyncio.gather(
        *(
            reserve(person, showtime_id, [seat])
            for person in people
            for showtime_id in showtimes
        )
    )

    assert _codes(responses) == {201: 3, 409: 15}
    for showtime_id in showtimes:
        assert await _assert_consistent(catalog, showtime_id) == [seat]


async def test_a_released_seat_has_one_new_owner_who_keeps_it(
    catalog: Catalog, new_client: ClientFactory
) -> None:
    showtime_id = await catalog.showtime()
    seat = (await catalog.seat_ids(showtime_id))[0]
    first, *waiting = await _crowd(new_client, 9)
    reservation = (await reserve(first, showtime_id, [seat])).json()["data"]
    cancel = f"/reservations/{reservation['id']}/cancel"

    results = await asyncio.gather(
        *(first.call("POST", cancel) for _ in range(4)),
        *(reserve(person, showtime_id, [seat]) for person in waiting),
    )

    assert _codes(results[:4]) == {200: 1, 409: 3}
    winners = _codes(results[4:])[201]
    assert winners <= 1
    if not winners:
        assert (await reserve(waiting[0], showtime_id, [seat])).status_code == 201
    # The old owner cannot take the seat from the new one.
    assert_error(await first.call("POST", cancel), 409, "reservation_not_cancellable")
    assert await _assert_consistent(catalog, showtime_id) == [seat]
    assert await _confirmed(first) == []


async def test_a_price_change_while_people_buy(
    catalog: Catalog, new_client: ClientFactory
) -> None:
    showtime_id = await catalog.showtime()
    seats = await catalog.seat_ids(showtime_id)
    people = await _crowd(new_client, 5)

    *sales, change = await asyncio.gather(
        *(
            reserve(person, showtime_id, seats[index * 2 : index * 2 + 2])
            for index, person in enumerate(people)
        ),
        catalog.admin.call("PATCH", f"/showtimes/{showtime_id}", json={"price": "60"}),
    )

    assert change.status_code == 200
    assert _codes(sales) == {201: 5}
    totals = [Decimal(item.json()["data"]["total_amount"]) for item in sales]
    # Two seats at the old or at the new price, never one of each.
    assert set(totals) <= {Decimal("91.00"), Decimal("120.00")}
    report = await catalog.admin.data(
        "GET",
        "/reports/revenue",
        params={
            "date_from": in_hours(0).date().isoformat(),
            "date_to": in_hours(96).date().isoformat(),
        },
    )
    assert Decimal(report["revenue"]) == sum(totals)
    assert report["reserved_seats"] == 10


@pytest.mark.parametrize("attempt", range(ROUNDS))
async def test_a_showtime_deleted_or_moved_while_people_buy(
    catalog: Catalog, new_client: ClientFactory, attempt: int
) -> None:
    people = await _crowd(new_client, 4)
    deleted, moved = [await catalog.showtime(in_hours(hours)) for hours in (24, 48)]
    seats = await catalog.seat_ids(deleted)
    start = in_hours(60).isoformat()

    async def admin(method: str, showtime_id: int, **options: Any) -> Response:
        # Another place in the queue on each attempt.
        await asyncio.sleep(attempt * 0.004)
        return await catalog.admin.call(method, f"/showtimes/{showtime_id}", **options)

    removal, change, *sales = await asyncio.gather(
        admin("DELETE", deleted),
        admin("PATCH", moved, json={"starts_at": start}),
        *(
            reserve(person, showtime_id, [seat])
            for showtime_id in (deleted, moved)
            for person, seat in zip(people, seats, strict=False)
        ),
    )

    if removal.status_code == 204:
        assert _codes(sales[:4]) == {404: 4}
    else:
        assert_error(removal, 409, "showtime_has_reservations")
        assert _codes(sales[:4]) == {201: 4}
        await _assert_consistent(catalog, deleted)
    # Nobody has a ticket whose time changed after buying it.
    assert _codes(sales[4:]) == {201: 4}
    final = (await catalog.admin.data("GET", f"/showtimes/{moved}"))["starts_at"]
    assert {item.json()["data"]["showtime"]["starts_at"] for item in sales[4:]} == {
        final
    }
    if change.status_code != 200:
        assert_error(change, 409, "showtime_has_reservations")


async def test_nobody_exceeds_the_seat_limit_with_several_reservations(
    user: Client, catalog: Catalog, new_client: ClientFactory
) -> None:
    room = {"name": "Large", "row_count": 4, "seats_per_row": 10}
    large = await catalog.admin.data("POST", "/auditoriums", json=room)
    catalog.auditorium_id = large["id"]
    showtime_id = await catalog.showtime()
    seats = await catalog.seat_ids(showtime_id)
    other = await new_client()

    # Different seats at once: only the limit of 10 can reject them.
    *own, theirs = await asyncio.gather(
        *(reserve(user, showtime_id, seats[i : i + 4]) for i in range(0, 24, 4)),
        reserve(other, showtime_id, seats[24:34]),
    )

    assert _codes(own) == {201: 2, 409: 4}
    assert theirs.status_code == 201
    rejected = await reserve(user, showtime_id, seats[34:37])
    assert_error(rejected, 409, "seat_limit_reached")
    assert rejected.json()["message"].endswith("you have 8")
    assert (await reserve(user, showtime_id, seats[34:36])).status_code == 201
    assert len(await _assert_consistent(catalog, showtime_id)) == 20

    # Another showtime has its own count, and cancelling gives the seats back.
    assert (
        await reserve(user, await catalog.showtime(in_hours(72)), seats[:10])
    ).status_code == 201
    first = next(item for item in own if item.status_code == 201).json()["data"]["id"]
    await user.data("POST", f"/reservations/{first}/cancel")
    assert (await reserve(user, showtime_id, seats[36:40])).status_code == 201
    assert_error(
        await reserve(user, showtime_id, [seats[-1]]), 409, "seats_unavailable"
    )


async def test_one_account_per_email(new_client: ClientFactory) -> None:
    guests = [await new_client(None) for _ in range(8)]
    body = registration()

    responses = await asyncio.gather(
        *(guest.call("POST", "/auth/register", json=body) for guest in guests)
    )

    assert _codes(responses) == {201: 1, 409: 7}


@pytest.mark.parametrize("attempt", range(ROUNDS))
@pytest.mark.parametrize("path", ["/genres", "/auditoriums"])
async def test_an_admin_renames_what_another_one_deletes(
    admin: Client, path: str, attempt: int
) -> None:
    size = {"row_count": 1, "seats_per_row": 1} if path == "/auditoriums" else {}
    created = [
        (await admin.data("POST", path, json={"name": f"N{number}"} | size))["id"]
        for number in range(6)
    ]
    method = "PATCH" if path == "/auditoriums" else "PUT"

    responses = await asyncio.gather(
        *(
            call
            for item in created
            for call in (
                admin.call(method, f"{path}/{item}", json={"name": f"New {item}"}),
                admin.call("DELETE", f"{path}/{item}"),
            )
        )
    )

    assert _codes(responses[1::2]) == {204: 6}
    assert set(_codes(responses[::2])) <= {200, 404}

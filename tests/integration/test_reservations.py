import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from src.config.database import get_session_factory
from src.models.reservation_models import Reservation, ReservationSeat
from src.models.user_models import User
from tests.conftest import (
    Catalog,
    Client,
    ClientFactory,
    assert_error,
    move_to_past,
    reserve,
)


async def test_reserve_several_seats(user: Client, catalog: Catalog) -> None:
    showtime_id = await catalog.showtime()
    seats = await catalog.seat_ids(showtime_id)

    response = await reserve(user, showtime_id, [seats[2], seats[0]])

    assert response.status_code == 201
    reservation = response.json()["data"]
    assert [seat["label"] for seat in reservation["seats"]] == ["A1", "A3"]
    assert reservation["total_amount"] == "91.00"
    assert reservation["status"] == "confirmed"
    assert reservation["cancellable"] is True
    assert reservation["showtime"]["movie"]["title"] == "Arrival"


async def test_reservation_is_all_or_nothing(user: Client, catalog: Catalog) -> None:
    showtime_id = await catalog.showtime()
    seats = await catalog.seat_ids(showtime_id)
    await reserve(user, showtime_id, [seats[0]])

    response = await reserve(user, showtime_id, seats[:3])

    assert_error(response, 409, "seats_unavailable")
    assert response.json()["message"] == "Seats already reserved: A1"
    showtime = await user.data("GET", f"/showtimes/{showtime_id}")
    assert showtime["available_seats"] == 9


async def test_reservation_validation(user: Client, catalog: Catalog) -> None:
    showtime_id = await catalog.showtime()
    seats = await catalog.seat_ids(showtime_id)
    room = await catalog.admin.data(
        "POST",
        "/auditoriums",
        json={"name": "Room 2", "row_count": 1, "seats_per_row": 1},
    )
    foreign = seats[-1] + 1
    assert room["capacity"] == 1

    cases = [
        (showtime_id, [], 422, "validation_error"),
        (showtime_id, [seats[0], seats[0]], 422, "validation_error"),
        (showtime_id, list(range(1, 12)), 422, "validation_error"),
        (showtime_id, [seats[0], foreign], 404, "seat_not_found"),
        (999999, [seats[0]], 404, "showtime_not_found"),
    ]
    for target, seat_ids, status, code in cases:
        assert_error(await reserve(user, target, seat_ids), status, code)


async def test_past_showtimes_cannot_be_reserved_or_cancelled(
    user: Client, catalog: Catalog
) -> None:
    showtime_id = await catalog.showtime()
    seats = await catalog.seat_ids(showtime_id)
    reservation = (await reserve(user, showtime_id, [seats[0]])).json()["data"]
    await move_to_past(showtime_id)
    path = f"/reservations/{reservation['id']}"

    assert_error(
        await reserve(user, showtime_id, [seats[1]]), 409, "showtime_not_bookable"
    )
    assert_error(
        await user.call("POST", f"{path}/cancel"), 409, "reservation_not_cancellable"
    )
    assert (await user.data("GET", path))["cancellable"] is False


async def test_parallel_requests_for_one_seat_have_one_winner(
    catalog: Catalog, new_client: ClientFactory
) -> None:
    showtime_id = await catalog.showtime()
    seats = await catalog.seat_ids(showtime_id)
    clients = [await new_client() for _ in range(8)]

    # Every request also asks for another seat, in different orders.
    responses = await asyncio.gather(
        *(
            reserve(client, showtime_id, [seats[index % 4 + 1], seats[0]])
            for index, client in enumerate(clients)
        )
    )

    assert sorted(item.status_code for item in responses) == [201, *[409] * 7]
    showtime = await catalog.admin.data("GET", f"/showtimes/{showtime_id}")
    assert showtime["available_seats"] == 8


async def test_parallel_requests_fill_the_room_exactly(
    catalog: Catalog, new_client: ClientFactory
) -> None:
    showtime_id = await catalog.showtime()
    seats = await catalog.seat_ids(showtime_id)
    clients = [await new_client() for _ in range(3)]

    responses = await asyncio.gather(
        *(reserve(client, showtime_id, [seat]) for client in clients for seat in seats)
    )

    codes = [item.status_code for item in responses]
    assert codes.count(201) == 10
    assert codes.count(409) == 20


async def test_database_rejects_a_second_holder(user: Client, catalog: Catalog) -> None:
    """The unique key protects the seat even without the service's lock."""
    showtime_id = await catalog.showtime()
    seats = await catalog.seat_ids(showtime_id)
    await reserve(user, showtime_id, [seats[0]])

    async with get_session_factory()() as session:
        user_id = await session.scalar(
            select(User.id).where(User.public_id == user.user_id)
        )
        session.add(
            Reservation(
                user_id=user_id,
                showtime_id=showtime_id,
                total_amount=0,
                seats=[ReservationSeat(seat_id=seats[0], price=0)],
            )
        )
        with pytest.raises(IntegrityError, match="uq_reservation_seats_holder"):
            await session.commit()


async def test_cancel_frees_the_seats_and_keeps_history(
    user: Client, catalog: Catalog, new_client: ClientFactory
) -> None:
    other = await new_client()
    showtime_id = await catalog.showtime()
    seats = await catalog.seat_ids(showtime_id)

    # Repeating the cycle proves that several cancelled rows can coexist.
    for client in (user, other, user):
        reservation = (await reserve(client, showtime_id, [seats[0]])).json()["data"]
        path = f"/reservations/{reservation['id']}/cancel"
        cancelled = await client.data("POST", path)
        assert cancelled["status"] == "cancelled"
        assert cancelled["cancelled_at"] is not None
        assert [seat["label"] for seat in cancelled["seats"]] == ["A1"]
        assert_error(
            await client.call("POST", path), 409, "reservation_not_cancellable"
        )

    history = await user.data("GET", "/reservations", params={"status": "cancelled"})
    assert history["meta"]["total_items"] == 2


async def test_reservations_are_private(
    user: Client, catalog: Catalog, new_client: ClientFactory
) -> None:
    stranger = await new_client()
    showtime_id = await catalog.showtime()
    seats = await catalog.seat_ids(showtime_id)
    reservation = (await reserve(user, showtime_id, [seats[0]])).json()["data"]
    path = f"/reservations/{reservation['id']}"

    assert_error(await stranger.call("GET", path), 404, "reservation_not_found")
    for client in (stranger, catalog.admin):
        assert_error(
            await client.call("POST", f"{path}/cancel"), 404, "reservation_not_found"
        )
    assert (await catalog.admin.call("GET", path)).status_code == 200
    assert (await stranger.data("GET", "/reservations"))["items"] == []
    assert_error(
        await user.call("GET", f"/reservations/{uuid4()}"), 404, "reservation_not_found"
    )


async def test_reservation_filters(user: Client, catalog: Catalog) -> None:
    showtime_id = await catalog.showtime()
    seats = await catalog.seat_ids(showtime_id)
    await reserve(user, showtime_id, [seats[0]])
    await reserve(catalog.admin, showtime_id, [seats[1]])

    async def total(client: Client, path: str, **params: object) -> int:
        page = await client.data("GET", path, params=params)
        return int(page["meta"]["total_items"])

    assert await total(user, "/reservations", period="upcoming") == 1
    assert await total(user, "/reservations", period="past") == 0
    everything = "/admin/reservations"
    assert await total(catalog.admin, everything) == 2
    assert await total(catalog.admin, everything, user_id=user.user_id) == 1
    assert await total(catalog.admin, everything, showtime_id=999999) == 0
    page = await catalog.admin.data("GET", everything)
    assert page["items"][1]["user"]["email"] == user.email

from datetime import datetime
from zoneinfo import ZoneInfo

from tests.conftest import Catalog, Client, assert_error, reserve

LA_PAZ = ZoneInfo("America/La_Paz")


async def test_reports_count_only_confirmed_sales(
    user: Client, catalog: Catalog
) -> None:
    admin = catalog.admin
    first = await catalog.showtime(datetime(2030, 5, 20, 23, 30, tzinfo=LA_PAZ))
    second = await catalog.showtime(datetime(2030, 5, 21, 20, tzinfo=LA_PAZ))
    cancelled = await catalog.showtime(datetime(2030, 5, 21, 10, tzinfo=LA_PAZ))
    outside = await catalog.showtime(datetime(2030, 5, 22, 10, tzinfo=LA_PAZ))
    seats = await catalog.seat_ids(first)
    await reserve(user, first, seats[:3])
    await reserve(user, second, seats[:1])
    dropped = (await reserve(user, second, seats[1:5])).json()["data"]
    await user.data("POST", f"/reservations/{dropped['id']}/cancel")
    await reserve(user, cancelled, seats[:2])
    await reserve(user, outside, seats[:2])
    await admin.data("POST", f"/showtimes/{cancelled}/cancel")
    params = {"date_from": "2030-05-20", "date_to": "2030-05-21"}

    revenue = await admin.data("GET", "/reports/revenue", params=params)
    rows = await admin.data("GET", "/reports/showtimes", params=params)

    totals = {
        "capacity": 20,
        "reserved_seats": 4,
        "occupancy_rate": 0.2,
        "revenue": "182.00",
        "showtimes": 2,
    }
    assert revenue.items() >= totals.items()
    assert revenue["currency"] == "BOB"
    (movie,) = revenue["movies"]
    assert movie.items() >= totals.items()
    assert [
        (row["showtime_id"], row["status"], row["reserved_seats"], row["revenue"])
        for row in rows["items"]
    ] == [
        (first, "scheduled", 3, "136.50"),
        (cancelled, "cancelled", 0, "0.00"),
        (second, "scheduled", 1, "45.50"),
    ]
    assert rows["meta"]["total_items"] == 3
    other_movie = await admin.data(
        "GET", "/reports/showtimes", params=params | {"movie_id": 999999}
    )
    assert other_movie["items"] == []


async def test_empty_report(admin: Client) -> None:
    params = {"date_from": "2030-05-20", "date_to": "2030-05-20"}

    report = await admin.data("GET", "/reports/revenue", params=params)

    assert report["revenue"] == "0.00"
    assert report["occupancy_rate"] == 0
    assert report["movies"] == []


async def test_report_range_limits(admin: Client) -> None:
    for start, end in (("2030-05-21", "2030-05-20"), ("2030-01-01", "2031-01-02")):
        response = await admin.call(
            "GET", "/reports/revenue", params={"date_from": start, "date_to": end}
        )
        assert_error(response, 422, "invalid_date_range")

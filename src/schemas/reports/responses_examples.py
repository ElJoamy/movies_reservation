from typing import Any

from src.config.settings import get_cinema_settings
from src.schemas.common.examples import Examples, example, listing

_MOVIE = {"movie_id": 3, "movie_title": "Arrival"}
_SOLD: dict[str, Any] = _MOVIE | {
    "showtime_id": 21,
    "auditorium_name": "Room 1",
    "starts_at": "2030-05-21T00:00:00Z",
    "status": "scheduled",
    "capacity": 96,
    "reserved_seats": 24,
    "occupancy_rate": 0.25,
    "revenue": "1080.00",
}
_EMPTY: dict[str, Any] = _SOLD | {
    "showtime_id": 22,
    "starts_at": "2030-05-22T00:00:00Z",
    "reserved_seats": 0,
    "occupancy_rate": 0.0,
    "revenue": "0.00",
}
_TOTALS: dict[str, Any] = {
    "showtimes": 2,
    "capacity": 192,
    "reserved_seats": 24,
    "occupancy_rate": 0.125,
    "revenue": "1080.00",
}
_PERIOD = {
    "date_from": "2030-05-01",
    "date_to": "2030-05-31",
    "currency": get_cinema_settings().currency,
}

GET_REVENUE_REPORT_EXAMPLES: Examples = {
    "sales": example(
        "Period with sales",
        "Report generated",
        _PERIOD | _TOTALS | {"movies": [_MOVIE | _TOTALS]},
    ),
    "empty": example(
        "Period without showtimes",
        "Report generated",
        _PERIOD
        | {
            "showtimes": 0,
            "capacity": 0,
            "reserved_seats": 0,
            "occupancy_rate": 0.0,
            "revenue": "0.00",
            "movies": [],
        },
    ),
}
GET_SHOWTIME_REPORT_EXAMPLES: Examples = listing(
    "Report generated", [_SOLD, _EMPTY], 40, "No showtimes in the period"
)

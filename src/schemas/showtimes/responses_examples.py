from typing import Any

from src.config.settings import get_cinema_settings
from src.schemas.auditoriums.responses_examples import AUDITORIUM_SUMMARY
from src.schemas.common.examples import Examples, example, listing
from src.schemas.movies.responses_examples import MINIMAL_MOVIE, MOVIE, MOVIE_SUMMARY

_SLOT: dict[str, Any] = {
    "id": 21,
    "auditorium": AUDITORIUM_SUMMARY,
    "starts_at": "2030-05-21T00:00:00Z",
    "ends_at": "2030-05-21T01:56:00Z",
    "price": "45.00",
    "status": "scheduled",
    "bookable": True,
    "capacity": 96,
    "available_seats": 80,
}
SHOWTIME = _SLOT | {"movie": MOVIE_SUMMARY}
_NEW = SHOWTIME | {"available_seats": 96}
_CANCELLED = SHOWTIME | {
    "id": 22,
    "status": "cancelled",
    "bookable": False,
    "available_seats": 96,
}
_DAY = {"date": "2030-05-20", "timezone": get_cinema_settings().timezone}


def _seat(seat_id: int, number: int, available: bool) -> dict[str, Any]:
    return {
        "id": seat_id,
        "label": f"B{number}",
        "row_label": "B",
        "seat_number": number,
        "available": available,
    }


def _seat_map(*available: bool) -> dict[str, Any]:
    seats = [_seat(13 + i, i + 1, free) for i, free in enumerate(available)]
    return {
        "showtime_id": 21,
        "capacity": len(seats),
        "available_seats": sum(available),
        "seats": seats,
    }


GET_BILLBOARD_EXAMPLES: Examples = {
    "movies": example(
        "Movies of the day",
        "Billboard retrieved",
        _DAY
        | {
            "movies": [
                MOVIE | {"showtimes": [_SLOT]},
                MINIMAL_MOVIE
                | {
                    "showtimes": [
                        _SLOT
                        | {
                            "id": 23,
                            "auditorium": {"id": 2, "name": "Room 2"},
                            "ends_at": "2030-05-21T01:30:00Z",
                            "capacity": 50,
                            "available_seats": 0,
                        }
                    ]
                },
            ]
        },
    ),
    "empty": example(
        "No showtimes that day", "Billboard retrieved", _DAY | {"movies": []}
    ),
}
LIST_SHOWTIMES_EXAMPLES: Examples = listing(
    "Showtimes retrieved", [SHOWTIME, _CANCELLED], 42, "No showtime matches"
)
GET_SHOWTIME_EXAMPLES: Examples = {
    "scheduled": example("Scheduled", "Showtime retrieved", SHOWTIME),
    "cancelled": example("Cancelled", "Showtime retrieved", _CANCELLED),
}
CREATE_SHOWTIME_EXAMPLES: Examples = {
    "created": example("Every seat is free", "Showtime scheduled", _NEW)
}
UPDATE_SHOWTIME_EXAMPLES: Examples = {
    "updated": example("New price", "Showtime updated", SHOWTIME | {"price": "50.00"})
}
CANCEL_SHOWTIME_EXAMPLES: Examples = {
    "with_reservations": example(
        "Its reservations are cancelled too",
        "Showtime cancelled",
        {"showtime_id": 21, "cancelled_reservations": 4},
    ),
    "without_reservations": example(
        "Nobody had reserved",
        "Showtime cancelled",
        {"showtime_id": 21, "cancelled_reservations": 0},
    ),
}
GET_SEAT_MAP_EXAMPLES: Examples = {
    "available": example(
        "Some seats are free", "Seats retrieved", _seat_map(False, True, True)
    ),
    "sold_out": example("Sold out", "Seats retrieved", _seat_map(False, False, False)),
}

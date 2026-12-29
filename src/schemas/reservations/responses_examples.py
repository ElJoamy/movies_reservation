from typing import Any

from src.schemas.auditoriums.responses_examples import AUDITORIUM_SUMMARY
from src.schemas.common.examples import Examples, example, listing
from src.schemas.movies.responses_examples import MOVIE_SUMMARY
from src.schemas.users.responses_examples import USER

_OLDER_ID = "0b9f6e3d-48a7-4c21-b5f8-d13a7ce65902"
_CONFIRMED: dict[str, Any] = {
    "id": "c5e0d7a2-91b4-4f38-a6cd-7b2e4f1080d9",
    "status": "confirmed",
    "showtime": {
        "id": 21,
        "starts_at": "2030-05-21T00:00:00Z",
        "ends_at": "2030-05-21T01:56:00Z",
        "movie": MOVIE_SUMMARY,
        "auditorium": AUDITORIUM_SUMMARY,
    },
    "seats": [
        {"seat_id": 15, "label": "B3", "price": "45.00"},
        {"seat_id": 16, "label": "B4", "price": "45.00"},
    ],
    "total_amount": "90.00",
    "cancellable": True,
    "created_at": "2030-05-18T15:04:05Z",
    "cancelled_at": None,
}
_CANCELLED = _CONFIRMED | {
    "status": "cancelled",
    "cancellable": False,
    "cancelled_at": "2030-05-19T09:30:00Z",
}
_ATTENDED = _CONFIRMED | {"cancellable": False}
_OWNER = {
    "user": {
        "id": USER["id"],
        "full_name": "Ana Rojas",
        "email": "ana@example.com",
    }
}

CREATE_RESERVATION_EXAMPLES: Examples = {
    "confirmed": example("Two seats", "Seats reserved", _CONFIRMED)
}
GET_RESERVATION_EXAMPLES: Examples = {
    "upcoming": example(
        "It can still be cancelled", "Reservation retrieved", _CONFIRMED
    ),
    "past": example("The showtime already started", "Reservation retrieved", _ATTENDED),
    "cancelled": example("Cancelled", "Reservation retrieved", _CANCELLED),
}
CANCEL_RESERVATION_EXAMPLES: Examples = {
    "cancelled": example(
        "The seats are free again", "Reservation cancelled", _CANCELLED
    )
}
LIST_MY_RESERVATIONS_EXAMPLES: Examples = listing(
    "Reservations retrieved",
    [_CONFIRMED, _CANCELLED | {"id": _OLDER_ID}],
    12,
    "No reservation matches",
)
LIST_ALL_RESERVATIONS_EXAMPLES: Examples = listing(
    "Reservations retrieved",
    [_CONFIRMED | _OWNER, _CANCELLED | {"id": _OLDER_ID} | _OWNER],
    250,
    "No reservation matches",
)

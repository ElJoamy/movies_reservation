"""Named request examples for the documentation. A test validates them."""

from fastapi.openapi.models import Example

from src.schemas.common.examples import request_example

CREATE_RESERVATION_REQUESTS: dict[str, Example] = {
    "one_seat": request_example("One seat", {"showtime_id": 21, "seat_ids": [15]}),
    "several_seats": request_example(
        "Several seats, all or none", {"showtime_id": 21, "seat_ids": [15, 16]}
    ),
}

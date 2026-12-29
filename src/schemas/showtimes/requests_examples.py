"""Named request examples for the documentation. A test validates them."""

from fastapi.openapi.models import Example

from src.schemas.common.examples import request_example

CREATE_SHOWTIME_REQUESTS: dict[str, Example] = {
    "showtime": request_example(
        "Schedule at 20:00 in Bolivia",
        {
            "movie_id": 3,
            "auditorium_id": 1,
            "starts_at": "2030-05-20T20:00:00-04:00",
            "price": "45.00",
        },
    )
}
UPDATE_SHOWTIME_REQUESTS: dict[str, Example] = {
    "price": request_example("Change the price", {"price": "50.00"}),
    "start": request_example(
        "Move it, before any reservation",
        {"starts_at": "2030-05-20T21:00:00-04:00"},
    ),
}

"""Named request examples for the documentation. A test validates them."""

from fastapi.openapi.models import Example

from src.schemas.common.examples import request_example

CREATE_AUDITORIUM_REQUESTS: dict[str, Example] = {
    "room": request_example(
        "A room of 96 seats",
        {"name": "Room 1", "row_count": 8, "seats_per_row": 12},
    )
}
RENAME_AUDITORIUM_REQUESTS: dict[str, Example] = {
    "room": request_example("New name", {"name": "Room 1 - 3D"})
}

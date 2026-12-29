from typing import Any

from src.schemas.common.examples import Examples, example

AUDITORIUM_SUMMARY: dict[str, Any] = {"id": 1, "name": "Room 1"}
AUDITORIUM: dict[str, Any] = AUDITORIUM_SUMMARY | {
    "row_count": 8,
    "seats_per_row": 12,
    "capacity": 96,
}

LIST_AUDITORIUMS_EXAMPLES: Examples = {
    "auditoriums": example(
        "Rooms of the cinema",
        "Auditoriums retrieved",
        [
            AUDITORIUM,
            {
                "id": 2,
                "name": "Room 2",
                "row_count": 5,
                "seats_per_row": 10,
                "capacity": 50,
            },
        ],
    ),
    "empty": example("No rooms yet", "Auditoriums retrieved", []),
}
CREATE_AUDITORIUM_EXAMPLES: Examples = {
    "created": example("Room and seats", "Auditorium created", AUDITORIUM)
}
RENAME_AUDITORIUM_EXAMPLES: Examples = {
    "renamed": example(
        "New name", "Auditorium updated", AUDITORIUM | {"name": "Room 1 - 3D"}
    )
}

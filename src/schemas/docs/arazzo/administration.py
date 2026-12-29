from typing import Any

from src.schemas.docs.arazzo.shared import (
    CREDENTIALS,
    day,
    identifier,
    inputs,
    login,
    step,
    text,
)


def workflows() -> list[dict[str, Any]]:
    return [
        {
            "workflowId": "publishShowtime",
            "summary": "How to publish a movie from nothing (admin)",
            "description": (
                "Create the genre, the movie and the auditorium, and schedule the "
                "first showtime. Every write needs the CSRF header."
            ),
            "inputs": inputs(
                {
                    **CREDENTIALS,
                    "genre": text("New genre name"),
                    "title": text("Movie title"),
                    "description": text("Synopsis"),
                    "poster_url": text("http(s) address of the poster image"),
                    "duration_minutes": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 600,
                        "description": "Movie length",
                    },
                    "auditorium": text("New auditorium name"),
                    "starts_at": {
                        "type": "string",
                        "format": "date-time",
                        "description": "Start with UTC offset",
                    },
                    "price": text("Price per seat, such as `45.00`"),
                }
            ),
            "steps": [
                login(),
                step(
                    "genre",
                    "createGenre",
                    "Create the genre.",
                    status=201,
                    body={"name": "$inputs.genre"},
                    outputs={"id": "/id"},
                ),
                step(
                    "movie",
                    "createMovie",
                    "Create the movie in that genre.",
                    status=201,
                    body={
                        "title": "$inputs.title",
                        "description": "$inputs.description",
                        "poster_url": "$inputs.poster_url",
                        "duration_minutes": "$inputs.duration_minutes",
                        "genre_ids": ["$steps.genre.outputs.id"],
                    },
                    outputs={"id": "/id"},
                ),
                step(
                    "auditorium",
                    "createAuditorium",
                    "Create a room of 8 rows and 12 seats per row.",
                    status=201,
                    body={
                        "name": "$inputs.auditorium",
                        "row_count": 8,
                        "seats_per_row": 12,
                    },
                    outputs={"id": "/id"},
                ),
                step(
                    "showtime",
                    "createShowtime",
                    "Schedule the showtime.",
                    status=201,
                    body={
                        "movie_id": "$steps.movie.outputs.id",
                        "auditorium_id": "$steps.auditorium.outputs.id",
                        "starts_at": "$inputs.starts_at",
                        "price": "$inputs.price",
                    },
                    outputs={"id": "/id"},
                ),
            ],
            "outputs": {"showtimeId": "$steps.showtime.outputs.id"},
        },
        {
            "workflowId": "promoteUser",
            "summary": "How to give the admin role to a user (admin)",
            "description": "Find the user by email and promote them.",
            "inputs": inputs(
                {**CREDENTIALS, "search": text("Email of the user to promote")}
            ),
            "steps": [
                login(),
                step(
                    "users",
                    "listUsers",
                    "Find the user.",
                    parameters={"search": ("query", "$inputs.search")},
                    outputs={"userId": "/items/0/id"},
                ),
                step(
                    "promote",
                    "changeUserRole",
                    "Assign the role, with the CSRF header.",
                    parameters={"user_id": ("path", "$steps.users.outputs.userId")},
                    body={"role": "admin"},
                    outputs={"role": "/role"},
                ),
            ],
            "outputs": {"role": "$steps.promote.outputs.role"},
        },
        {
            "workflowId": "reviewSales",
            "summary": "How to review revenue and occupancy (admin)",
            "description": "Read the totals and the detail of each showtime.",
            "inputs": inputs(
                {
                    **CREDENTIALS,
                    "date_from": day("First day"),
                    "date_to": day("Last day, included"),
                }
            ),
            "steps": [
                login(),
                *(
                    step(
                        step_id,
                        operation_id,
                        description,
                        parameters={
                            "date_from": ("query", "$inputs.date_from"),
                            "date_to": ("query", "$inputs.date_to"),
                        },
                        outputs=outputs,
                    )
                    for step_id, operation_id, description, outputs in (
                        (
                            "revenue",
                            "getRevenueReport",
                            "Totals and revenue by movie.",
                            {"revenue": "/revenue"},
                        ),
                        (
                            "occupancy",
                            "getShowtimeReport",
                            "Occupancy of each showtime.",
                            {"showtimes": "/items"},
                        ),
                    )
                ),
            ],
            "outputs": {
                "revenue": "$steps.revenue.outputs.revenue",
                "showtimes": "$steps.occupancy.outputs.showtimes",
            },
        },
        {
            "workflowId": "correctCatalog",
            "summary": "How to correct a genre, a movie and a room (admin)",
            "description": "Find each one and change its data.",
            "inputs": inputs(
                {
                    **CREDENTIALS,
                    "search": text("Part of the title of the movie"),
                    "genre": text("New name of its first genre"),
                    "director": text("Director of the movie"),
                    "auditorium": text("New name of the first room"),
                }
            ),
            "steps": [
                login(),
                step(
                    "movies",
                    "listMovies",
                    "Find the movie by its title.",
                    parameters={"search": ("query", "$inputs.search")},
                    outputs={"id": "/items/0/id", "genreId": "/items/0/genres/0/id"},
                ),
                step(
                    "genre",
                    "renameGenre",
                    "Correct the genre, in every movie that has it.",
                    parameters={"genre_id": ("path", "$steps.movies.outputs.genreId")},
                    body={"name": "$inputs.genre"},
                ),
                step(
                    "movie",
                    "updateMovie",
                    "Send only the fields that change.",
                    parameters={"movie_id": ("path", "$steps.movies.outputs.id")},
                    body={"director": "$inputs.director"},
                    outputs={"director": "/director"},
                ),
                step(
                    "auditoriums",
                    "listAuditoriums",
                    "Find the room.",
                    outputs={"id": "/0/id"},
                ),
                step(
                    "auditorium",
                    "renameAuditorium",
                    "Rename it. Its seats cannot change.",
                    parameters={
                        "auditorium_id": ("path", "$steps.auditoriums.outputs.id")
                    },
                    body={"name": "$inputs.auditorium"},
                    outputs={"name": "/name"},
                ),
            ],
            "outputs": {
                "director": "$steps.movie.outputs.director",
                "auditorium": "$steps.auditorium.outputs.name",
            },
        },
        {
            "workflowId": "cancelShowtime",
            "summary": "How to change or cancel a showtime with reservations (admin)",
            "description": (
                "Find the first showtime of the day, change its price, see who "
                "reserved, and cancel it with all its reservations. Existing "
                "reservations keep their price, and the start can no longer change."
            ),
            "inputs": inputs(
                {
                    **CREDENTIALS,
                    "date": day("Day in the cinema timezone"),
                    "price": text("New price per seat, such as `50.00`"),
                }
            ),
            "steps": [
                login(),
                step(
                    "showtimes",
                    "listShowtimes",
                    "Showtimes of the day.",
                    parameters={"date": ("query", "$inputs.date")},
                    outputs={"id": "/items/0/id"},
                ),
                step(
                    "price",
                    "updateShowtime",
                    "Change the price of the next reservations.",
                    parameters={"showtime_id": ("path", "$steps.showtimes.outputs.id")},
                    body={"price": "$inputs.price"},
                    outputs={"price": "/price"},
                ),
                step(
                    "reservations",
                    "listAllReservations",
                    "People to inform; the API does not send messages.",
                    parameters={
                        "showtime_id": ("query", "$steps.showtimes.outputs.id"),
                        "status": ("query", "confirmed"),
                    },
                    outputs={"total": "/meta/total_items"},
                ),
                step(
                    "cancel",
                    "cancelShowtime",
                    "Cancel the showtime and its reservations.",
                    parameters={"showtime_id": ("path", "$steps.showtimes.outputs.id")},
                    outputs={"cancelled": "/cancelled_reservations"},
                ),
            ],
            "outputs": {
                "price": "$steps.price.outputs.price",
                "reservations": "$steps.reservations.outputs.total",
                "cancelled": "$steps.cancel.outputs.cancelled",
            },
        },
        {
            "workflowId": "undoPublication",
            "summary": "How to delete a movie published by mistake (admin)",
            "description": (
                "Delete in the opposite order of `publishShowtime`: what is in use "
                "answers `409`. A showtime with reservations is cancelled instead."
            ),
            "inputs": inputs(
                {
                    **CREDENTIALS,
                    "showtime_id": identifier("Showtime without reservations"),
                    "movie_id": identifier("Movie without other showtimes"),
                    "auditorium_id": identifier("Room without other showtimes"),
                    "genre_id": identifier("Genre without other movies"),
                }
            ),
            "steps": [
                login(),
                *(
                    step(
                        name,
                        f"delete{name.title()}",
                        f"Delete the {name}.",
                        status=204,
                        parameters={f"{name}_id": ("path", f"$inputs.{name}_id")},
                    )
                    for name in ("showtime", "movie", "auditorium", "genre")
                ),
            ],
            "outputs": {"userId": "$steps.login.outputs.userId"},
        },
    ]

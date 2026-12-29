from typing import Any

from src.schemas.docs.arazzo.shared import CREDENTIALS, day, inputs, login, step


def workflows() -> list[dict[str, Any]]:
    return [
        {
            "workflowId": "chooseMovie",
            "summary": "How to find a movie by genre and see when it is shown",
            "description": (
                "Uses the first genre, movie and showtime of each list. A real client "
                "lets the user choose."
            ),
            "inputs": inputs(CREDENTIALS),
            "steps": [
                login(),
                step(
                    "genres",
                    "listGenres",
                    "Genres to filter with.",
                    outputs={"genreId": "/0/id"},
                ),
                step(
                    "movies",
                    "listMovies",
                    "Movies of the genre.",
                    parameters={"genre_id": ("query", "$steps.genres.outputs.genreId")},
                    outputs={"movieId": "/items/0/id"},
                ),
                step(
                    "movie",
                    "getMovie",
                    "Synopsis, poster and duration.",
                    parameters={"movie_id": ("path", "$steps.movies.outputs.movieId")},
                    outputs={"title": "/title"},
                ),
                step(
                    "showtimes",
                    "listShowtimes",
                    "When and where it is shown.",
                    parameters={"movie_id": ("query", "$steps.movies.outputs.movieId")},
                    outputs={"showtimeId": "/items/0/id"},
                ),
                step(
                    "showtime",
                    "getShowtime",
                    "Price and free seats now.",
                    parameters={
                        "showtime_id": ("path", "$steps.showtimes.outputs.showtimeId")
                    },
                    outputs={"availableSeats": "/available_seats"},
                ),
            ],
            "outputs": {
                "title": "$steps.movie.outputs.title",
                "showtimeId": "$steps.showtimes.outputs.showtimeId",
                "availableSeats": "$steps.showtime.outputs.availableSeats",
            },
        },
        {
            "workflowId": "reserveSeats",
            "summary": "How to find a showtime and reserve a seat",
            "description": (
                "Reserves the first seat of the first showtime of the day. A real "
                "client lets the user choose and repeats `seats` after a `409 "
                "seats_unavailable`."
            ),
            "inputs": inputs(
                {
                    **CREDENTIALS,
                    "date": day("Day in the cinema timezone"),
                }
            ),
            "steps": [
                login(),
                step(
                    "billboard",
                    "getBillboard",
                    "Movies and showtimes of the day.",
                    parameters={"date": ("query", "$inputs.date")},
                    outputs={"showtimeId": "/movies/0/showtimes/0/id"},
                ),
                step(
                    "seats",
                    "getSeatMap",
                    "Seats and their availability.",
                    parameters={
                        "showtime_id": ("path", "$steps.billboard.outputs.showtimeId")
                    },
                    outputs={"seatId": "/seats/0/id"},
                ),
                step(
                    "reserve",
                    "createReservation",
                    "Reserve the seat with the CSRF header.",
                    status=201,
                    body={
                        "showtime_id": "$steps.billboard.outputs.showtimeId",
                        "seat_ids": ["$steps.seats.outputs.seatId"],
                    },
                    outputs={"reservationId": "/id", "total": "/total_amount"},
                ),
            ],
            "outputs": {
                "reservationId": "$steps.reserve.outputs.reservationId",
                "total": "$steps.reserve.outputs.total",
            },
        },
        {
            "workflowId": "cancelUpcomingReservation",
            "summary": "How to review and cancel an upcoming reservation",
            "description": (
                "List the confirmed upcoming reservations, open one and cancel it."
            ),
            "inputs": inputs(CREDENTIALS),
            "steps": [
                login(),
                step(
                    "reservations",
                    "listMyReservations",
                    "Confirmed reservations that can still be cancelled.",
                    parameters={
                        "status": ("query", "confirmed"),
                        "period": ("query", "upcoming"),
                    },
                    outputs={"reservationId": "/items/0/id"},
                ),
                step(
                    "detail",
                    "getReservation",
                    "Seats, price and whether it can still be cancelled.",
                    parameters={
                        "reservation_id": (
                            "path",
                            "$steps.reservations.outputs.reservationId",
                        )
                    },
                    outputs={"cancellable": "/cancellable"},
                ),
                step(
                    "cancel",
                    "cancelReservation",
                    "Cancel it and free its seats, with the CSRF header.",
                    parameters={
                        "reservation_id": (
                            "path",
                            "$steps.reservations.outputs.reservationId",
                        )
                    },
                    outputs={"status": "/status"},
                ),
            ],
            "outputs": {
                "cancellable": "$steps.detail.outputs.cancellable",
                "status": "$steps.cancel.outputs.status",
            },
        },
    ]

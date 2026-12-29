"""Named request examples for the documentation. A test validates them."""

from fastapi.openapi.models import Example

from src.schemas.common.examples import request_example
from src.schemas.movies.responses_examples import MINIMAL_MOVIE, MOVIE

CREATE_MOVIE_REQUESTS: dict[str, Example] = {
    "complete": request_example(
        "Every field",
        {
            "title": "Arrival",
            "description": MOVIE["description"],
            "year": 2016,
            "duration_minutes": 116,
            "director": "Denis Villeneuve",
            "poster_url": MOVIE["poster_url"],
            "genre_ids": [1],
        },
    ),
    "minimal": request_example(
        "Only the required fields",
        {
            "title": "Paper Boats",
            "description": MINIMAL_MOVIE["description"],
            "duration_minutes": 90,
            "poster_url": MINIMAL_MOVIE["poster_url"],
            "genre_ids": [2],
        },
    ),
}
UPDATE_MOVIE_REQUESTS: dict[str, Example] = {
    "one_field": request_example("Change the title", {"title": "Arrival (2016)"}),
    "genres": request_example("Replace every genre", {"genre_ids": [1, 2]}),
    "clear": request_example("Remove optional data", {"year": None, "director": None}),
}

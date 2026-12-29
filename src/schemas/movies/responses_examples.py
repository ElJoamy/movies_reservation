from typing import Any

from src.schemas.common.examples import Examples, example, listing
from src.schemas.genres.responses_examples import ADVENTURE, SCIENCE_FICTION

MOVIE_SUMMARY: dict[str, Any] = {
    "id": 3,
    "title": "Arrival",
    "duration_minutes": 116,
    "poster_url": "https://images.example.com/arrival.jpg",
}
MOVIE: dict[str, Any] = MOVIE_SUMMARY | {
    "description": "A linguist works with the military to talk to visitors.",
    "year": 2016,
    "director": "Denis Villeneuve",
    "genres": [SCIENCE_FICTION],
}
MINIMAL_MOVIE: dict[str, Any] = {
    "id": 4,
    "title": "Paper Boats",
    "duration_minutes": 90,
    "poster_url": "https://images.example.com/paper-boats.jpg",
    "description": "Two sisters follow a river to the sea.",
    "year": None,
    "director": None,
    "genres": [ADVENTURE],
}

LIST_MOVIES_EXAMPLES: Examples = listing(
    "Movies retrieved", [MOVIE, MINIMAL_MOVIE], 42, "No movie matches"
)
GET_MOVIE_EXAMPLES: Examples = {
    "complete": example("Every field", "Movie retrieved", MOVIE),
    "minimal": example("Without optional data", "Movie retrieved", MINIMAL_MOVIE),
}
CREATE_MOVIE_EXAMPLES: Examples = {
    "complete": example("Every field", "Movie created", MOVIE),
    "minimal": example("Only the required fields", "Movie created", MINIMAL_MOVIE),
}
UPDATE_MOVIE_EXAMPLES: Examples = {
    "updated": example(
        "New title", "Movie updated", MOVIE | {"title": "Arrival (2016)"}
    )
}

"""Named request examples for the documentation. A test validates them."""

from fastapi.openapi.models import Example

from src.schemas.common.examples import request_example

CREATE_GENRE_REQUESTS: dict[str, Example] = {
    "genre": request_example("Add a genre", {"name": "Science fiction"})
}
RENAME_GENRE_REQUESTS: dict[str, Example] = {
    "genre": request_example("Correct the name", {"name": "Sci-fi"})
}

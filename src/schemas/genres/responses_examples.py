from src.schemas.common.examples import Examples, example

ADVENTURE = {"id": 2, "name": "Adventure"}
SCIENCE_FICTION = {"id": 1, "name": "Science fiction"}

LIST_GENRES_EXAMPLES: Examples = {
    "genres": example(
        "Genres by name", "Genres retrieved", [ADVENTURE, SCIENCE_FICTION]
    ),
    "empty": example("No genres yet", "Genres retrieved", []),
}
CREATE_GENRE_EXAMPLES: Examples = {
    "created": example("New genre", "Genre created", SCIENCE_FICTION)
}
RENAME_GENRE_EXAMPLES: Examples = {
    "renamed": example(
        "New name", "Genre updated", SCIENCE_FICTION | {"name": "Sci-fi"}
    )
}

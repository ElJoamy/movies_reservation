"""Rules of the movies."""

from sqlalchemy.ext.asyncio import AsyncSession

from src.models.cinema_models import Genre, Movie
from src.repositories import genre_repository, movie_repository, showtime_repository
from src.schemas.common.pagination import PageParams
from src.schemas.movies.requests import MovieCreateRequest, MovieUpdateRequest
from src.utils.clock import utc_now
from src.utils.errors import (
    GenreNotFoundError,
    MovieDurationLockedError,
    MovieInUseError,
    MovieNotFoundError,
)


async def search_movies(
    db: AsyncSession, params: PageParams, search: str | None, genre_id: int | None
) -> tuple[list[Movie], int]:
    return await movie_repository.search(db, params, search, genre_id)


async def get_movie(db: AsyncSession, movie_id: int) -> Movie:
    movie = await movie_repository.get(db, movie_id)
    if movie is None:
        raise MovieNotFoundError
    return movie


async def _genres(db: AsyncSession, genre_ids: list[int]) -> list[Genre]:
    wanted = set(genre_ids)
    genres = await genre_repository.lock_many(db, wanted)
    if len(genres) != len(wanted):
        missing = sorted(wanted - {genre.id for genre in genres})
        raise GenreNotFoundError(f"Genres not found: {', '.join(map(str, missing))}")
    return genres


async def create_movie(db: AsyncSession, request: MovieCreateRequest) -> Movie:
    movie = Movie(
        **request.model_dump(exclude={"genre_ids"}),
        genres=await _genres(db, request.genre_ids),
    )
    db.add(movie)
    await db.commit()
    return movie


async def update_movie(
    db: AsyncSession, movie_id: int, request: MovieUpdateRequest
) -> Movie:
    movie = await movie_repository.lock(db, movie_id)
    if movie is None:
        raise MovieNotFoundError
    changes = request.changes()
    changes.pop("genre_ids", None)
    duration = changes.get("duration_minutes", movie.duration_minutes)
    if duration != movie.duration_minutes and await showtime_repository.movie_in_use(
        db, movie_id, scheduled_after=utc_now()
    ):
        raise MovieDurationLockedError
    if request.genre_ids is not None:
        movie.genres = await _genres(db, request.genre_ids)
    for name, value in changes.items():
        setattr(movie, name, value)
    await db.commit()
    return movie


async def delete_movie(db: AsyncSession, movie_id: int) -> None:
    movie = await movie_repository.lock(db, movie_id)
    if movie is None:
        raise MovieNotFoundError
    if await showtime_repository.movie_in_use(db, movie_id):
        raise MovieInUseError
    await db.delete(movie)
    await db.commit()

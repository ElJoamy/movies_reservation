"""Data access for movies. Callers own the transaction."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.models.cinema_models import Genre, Movie
from src.repositories.queries import contains, paginate
from src.schemas.common.pagination import PageParams


async def search(
    db: AsyncSession, params: PageParams, search: str | None, genre_id: int | None
) -> tuple[list[Movie], int]:
    query = (
        select(Movie)
        .options(selectinload(Movie.genres))
        .order_by(Movie.title, Movie.id)
    )
    if search:
        query = query.where(contains(Movie.title.expression, search))
    if genre_id:
        query = query.where(Movie.genres.any(Genre.id == genre_id))
    return await paginate(db, query, params)


async def get(db: AsyncSession, movie_id: int) -> Movie | None:
    return await db.scalar(
        select(Movie).where(Movie.id == movie_id).options(selectinload(Movie.genres))
    )


async def lock(
    db: AsyncSession, movie_id: int, *, shared: bool = False
) -> Movie | None:
    """A shared lock keeps the duration stable while scheduling."""
    return await db.scalar(
        select(Movie)
        .where(Movie.id == movie_id)
        .options(selectinload(Movie.genres))
        .with_for_update(read=shared)
        .execution_options(populate_existing=True)
    )

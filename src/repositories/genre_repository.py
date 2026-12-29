"""Data access for genres. Callers own the transaction."""

from collections.abc import Iterable

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.cinema_models import Genre, MovieGenre


async def list_all(db: AsyncSession) -> list[Genre]:
    return list(await db.scalars(select(Genre).order_by(Genre.name)))


async def lock_many(db: AsyncSession, genre_ids: Iterable[int]) -> list[Genre]:
    """Locked, so that nobody deletes them before the movie is saved."""
    rows = await db.scalars(
        select(Genre)
        .where(Genre.id.in_(genre_ids))
        .order_by(Genre.name)
        .with_for_update(read=True)
    )
    return list(rows)


async def lock(db: AsyncSession, genre_id: int) -> Genre | None:
    return await db.scalar(select(Genre).where(Genre.id == genre_id).with_for_update())


async def in_use(db: AsyncSession, genre_id: int) -> bool:
    found = await db.scalar(select(exists().where(MovieGenre.genre_id == genre_id)))
    return bool(found)

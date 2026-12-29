"""Rules of the genres."""

from sqlalchemy.ext.asyncio import AsyncSession

from src.models.cinema_models import Genre
from src.repositories import genre_repository
from src.services.unique_keys import flush_unique
from src.utils.errors import GenreExistsError, GenreInUseError, GenreNotFoundError


async def list_genres(db: AsyncSession) -> list[Genre]:
    return await genre_repository.list_all(db)


async def create_genre(db: AsyncSession, name: str) -> Genre:
    genre = Genre(name=name)
    db.add(genre)
    await flush_unique(db, GenreExistsError)
    await db.commit()
    return genre


async def rename_genre(db: AsyncSession, genre_id: int, name: str) -> Genre:
    # Locked, so that nobody deletes it before the new name is saved.
    genre = await genre_repository.lock(db, genre_id)
    if genre is None:
        raise GenreNotFoundError
    genre.name = name
    await flush_unique(db, GenreExistsError)
    await db.commit()
    return genre


async def delete_genre(db: AsyncSession, genre_id: int) -> None:
    genre = await genre_repository.lock(db, genre_id)
    if genre is None:
        raise GenreNotFoundError
    if await genre_repository.in_use(db, genre_id):
        raise GenreInUseError
    await db.delete(genre)
    await db.commit()

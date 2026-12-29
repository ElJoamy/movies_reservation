"""Commit helpers that translate the unique keys of MySQL."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.utils.errors import ApplicationError, duplicate_key


async def flush_unique(db: AsyncSession, taken: type[ApplicationError]) -> None:
    try:
        await db.flush()
    except IntegrityError as error:
        await db.rollback()
        if duplicate_key(error):
            raise taken from error
        raise

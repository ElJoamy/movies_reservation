"""Rules of the auditoriums. The seats are created with the room."""

from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.cinema_models import Auditorium, Seat
from src.repositories import auditorium_repository
from src.schemas.auditoriums.requests import AuditoriumCreateRequest
from src.services.unique_keys import flush_unique
from src.utils.errors import (
    AuditoriumExistsError,
    AuditoriumInUseError,
    AuditoriumNotFoundError,
)


async def list_auditoriums(db: AsyncSession) -> list[Auditorium]:
    return await auditorium_repository.list_all(db)


async def create_auditorium(
    db: AsyncSession, request: AuditoriumCreateRequest
) -> Auditorium:
    auditorium = Auditorium(**request.model_dump())
    db.add(auditorium)
    await flush_unique(db, AuditoriumExistsError)
    await db.execute(
        insert(Seat),
        [
            {
                "auditorium_id": auditorium.id,
                "row_label": chr(ord("A") + row),
                "seat_number": number,
            }
            for row in range(auditorium.row_count)
            for number in range(1, auditorium.seats_per_row + 1)
        ],
    )
    await db.commit()
    return auditorium


async def rename_auditorium(
    db: AsyncSession, auditorium_id: int, name: str
) -> Auditorium:
    # Locked, so that nobody deletes it before the new name is saved.
    auditorium = await auditorium_repository.lock(db, auditorium_id)
    if auditorium is None:
        raise AuditoriumNotFoundError
    auditorium.name = name
    await flush_unique(db, AuditoriumExistsError)
    await db.commit()
    return auditorium


async def delete_auditorium(db: AsyncSession, auditorium_id: int) -> None:
    auditorium = await auditorium_repository.lock(db, auditorium_id)
    if auditorium is None:
        raise AuditoriumNotFoundError
    if await auditorium_repository.has_showtimes(db, auditorium_id):
        raise AuditoriumInUseError
    await db.delete(auditorium)
    await db.commit()

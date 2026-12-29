"""Data access for auditoriums and their seats. Callers own the transaction."""

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.cinema_models import Auditorium, Seat, Showtime


async def list_all(db: AsyncSession) -> list[Auditorium]:
    rows = await db.scalars(select(Auditorium).order_by(Auditorium.name))
    return list(rows)


async def lock(db: AsyncSession, auditorium_id: int) -> Auditorium | None:
    return await db.scalar(
        select(Auditorium).where(Auditorium.id == auditorium_id).with_for_update()
    )


async def seats(db: AsyncSession, auditorium_id: int) -> list[Seat]:
    rows = await db.scalars(
        select(Seat)
        .where(Seat.auditorium_id == auditorium_id)
        .order_by(Seat.row_label, Seat.seat_number)
    )
    return list(rows)


async def has_showtimes(db: AsyncSession, auditorium_id: int) -> bool:
    found = await db.scalar(
        select(exists().where(Showtime.auditorium_id == auditorium_id))
    )
    return bool(found)

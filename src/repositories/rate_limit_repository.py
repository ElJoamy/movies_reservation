"""Atomic counters in MySQL, shared by every process. Callers own the transaction."""

from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.user_models import RateLimitCounter


async def increment(
    db: AsyncSession, bucket_key: str, now: datetime, window: timedelta
) -> tuple[int, datetime]:
    """Count one request; returns the total and the start of the window."""
    table = RateLimitCounter
    query = insert(table).values(bucket_key=bucket_key, hits=1, window_started_at=now)
    expired = table.window_started_at <= now - window
    # MySQL assigns in order: `hits` must read the previous window start.
    query = query.on_duplicate_key_update(
        [
            ("hits", func.if_(expired, 1, table.hits + 1)),
            (
                "window_started_at",
                func.if_(
                    expired,
                    query.inserted.window_started_at,
                    table.window_started_at,
                ),
            ),
        ]
    )
    await db.execute(query)
    row = await db.execute(
        select(table.hits, table.window_started_at).where(
            table.bucket_key == bucket_key
        )
    )
    hits, started_at = row.one()
    return hits, started_at


async def purge(db: AsyncSession, before: datetime) -> None:
    """Delete some old counters, without waiting for the ones in use."""
    table = RateLimitCounter
    keys = await db.scalars(
        select(table.bucket_key)
        .where(table.window_started_at <= before)
        .limit(100)
        .with_for_update(skip_locked=True)
    )
    await reset(db, keys.all())


async def reset(db: AsyncSession, bucket_keys: Sequence[str]) -> None:
    table = RateLimitCounter
    await db.execute(delete(table).where(table.bucket_key.in_(bucket_keys)))

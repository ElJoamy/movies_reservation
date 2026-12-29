"""Data access for sessions. Callers own the transaction."""

from sqlalchemy import ColumnElement, CursorResult, delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.user_models import User, UserSession
from src.utils.clock import utc_now


def _is_active() -> tuple[ColumnElement[bool], ...]:
    return (UserSession.revoked_at.is_(None), UserSession.expires_at > utc_now())


async def get_active_with_user(
    db: AsyncSession, session_id: str, user_id: str
) -> tuple[UserSession, User] | None:
    rows = await db.execute(
        select(UserSession, User)
        .join(User, User.id == UserSession.user_id)
        .where(
            UserSession.public_id == session_id,
            User.public_id == user_id,
            User.is_active.is_(True),
            *_is_active(),
        )
    )
    row = rows.one_or_none()
    return (row[0], row[1]) if row else None


async def list_active(db: AsyncSession, user_id: int) -> list[UserSession]:
    """The most recently used first."""
    rows = await db.scalars(
        select(UserSession)
        .where(UserSession.user_id == user_id, *_is_active())
        .order_by(UserSession.last_refreshed_at.desc(), UserSession.id.desc())
    )
    return list(rows)


async def lock_active(db: AsyncSession, session_id: str) -> UserSession | None:
    return await db.scalar(
        select(UserSession)
        .where(UserSession.public_id == session_id, *_is_active())
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def revoke(db: AsyncSession, user_id: int, session_id: str) -> bool:
    return await _revoke(db, user_id, UserSession.public_id == session_id) > 0


async def revoke_all(
    db: AsyncSession, user_id: int, *, except_session_id: str | None = None
) -> int:
    others = [UserSession.public_id != except_session_id] if except_session_id else []
    return await _revoke(db, user_id, *others)


async def _revoke(
    db: AsyncSession, user_id: int, *conditions: ColumnElement[bool]
) -> int:
    result = await db.execute(
        update(UserSession)
        .where(UserSession.user_id == user_id, *_is_active(), *conditions)
        .values(revoked_at=utc_now())
    )
    assert isinstance(result, CursorResult)  # noqa: S101
    return result.rowcount


async def purge_expired(db: AsyncSession, user_id: int) -> None:
    await db.execute(
        delete(UserSession).where(
            UserSession.user_id == user_id, UserSession.expires_at <= utc_now()
        )
    )

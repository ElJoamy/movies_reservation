"""Data access for users. Callers own the transaction."""

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.user_models import Role, User
from src.repositories.queries import contains, paginate
from src.schemas.common.pagination import PageParams


async def get(db: AsyncSession, public_id: str) -> User | None:
    return await db.scalar(select(User).where(User.public_id == public_id))


async def get_by_email(db: AsyncSession, email: str) -> User | None:
    return await db.scalar(select(User).where(User.email == email))


async def lock(db: AsyncSession, public_id: str) -> User | None:
    return await db.scalar(
        select(User)
        .where(User.public_id == public_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def lock_admins(db: AsyncSession) -> list[User]:
    rows = await db.scalars(
        select(User)
        .where(User.role == Role.ADMIN, User.is_active.is_(True))
        .order_by(User.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return list(rows)


async def search(
    db: AsyncSession, params: PageParams, search: str | None, role: Role | None
) -> tuple[list[User], int]:
    query = select(User).order_by(User.id)
    if role:
        query = query.where(User.role == role)
    if search:
        query = query.where(
            or_(
                contains(User.email.expression, search.lower()),
                contains(User.full_name.expression, search),
            )
        )
    return await paginate(db, query, params)

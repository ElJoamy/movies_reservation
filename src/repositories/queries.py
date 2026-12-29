"""Query helpers shared by the repositories."""

from sqlalchemy import ColumnElement, Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.schemas.common.pagination import PageParams


async def paginate[EntityT](
    db: AsyncSession, query: Select[tuple[EntityT]], params: PageParams
) -> tuple[list[EntityT], int]:
    """One page of rows and the total of matches."""
    total = await db.scalar(
        select(func.count()).select_from(query.order_by(None).subquery())
    )
    rows = await db.scalars(query.limit(params.page_size).offset(params.offset))
    return list(rows), total or 0


def contains(column: ColumnElement[str], value: str) -> ColumnElement[bool]:
    return column.icontains(value, autoescape=True)

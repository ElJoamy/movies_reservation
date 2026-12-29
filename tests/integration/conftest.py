"""Only these tests use MySQL: they recreate `<DB_NAME>_test` and empty it."""

import asyncio
from collections.abc import AsyncIterator

import pytest
from alembic.config import Config
from sqlalchemy import text

from alembic import command
from scripts.setup_local import create_database
from src.config.database import close_database, get_session_factory
from src.models.base import Base


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> None:
    async def recreate() -> None:
        async with get_session_factory()() as session:
            await session.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
            for table in await session.scalars(text("SHOW TABLES")):
                await session.execute(text(f"DROP TABLE `{table}`"))
        await close_database()

    create_database()
    asyncio.run(recreate())
    config = Config("alembic.ini")
    config.attributes["configure_logging"] = False
    command.upgrade(config, "head")


@pytest.fixture(autouse=True)
async def clean_tables(migrated_database: None) -> AsyncIterator[None]:
    yield
    async with get_session_factory()() as session:
        for table in reversed(Base.metadata.sorted_tables):
            await session.execute(table.delete())
        await session.commit()

"""Async engine and session lifecycle."""

import ssl
from collections.abc import AsyncIterator
from functools import cache
from typing import Any

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from src.config.settings import get_database_settings

RATE_LIMIT_POOL_SIZE = 5


def connect_args() -> dict[str, Any]:
    """Driver options shared by the API, the migrations and the scripts."""
    settings = get_database_settings()
    arguments: dict[str, Any] = {
        # TIMESTAMP columns are rendered in the session timezone.
        "init_command": "SET time_zone = '+00:00'",
        "connect_timeout": settings.connect_timeout_seconds,
    }
    if settings.ssl_ca:
        arguments["ssl"] = ssl.create_default_context(cafile=settings.ssl_ca)
    return arguments


def _create_engine(pool_size: int, max_overflow: int) -> AsyncEngine:
    settings = get_database_settings()
    return create_async_engine(
        settings.url,
        # Errors are logged, and their values can be emails or password hashes.
        hide_parameters=True,
        # Reads that follow a row lock must see what the previous holder
        # committed. MySQL's default REPEATABLE READ would return the snapshot
        # taken when the request was authenticated.
        isolation_level="READ COMMITTED",
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_timeout=settings.pool_timeout_seconds,
        pool_recycle=1800,
        pool_pre_ping=True,
        connect_args=connect_args(),
    )


@cache
def get_engine() -> AsyncEngine:
    settings = get_database_settings()
    return _create_engine(settings.pool_size, settings.max_overflow)


@cache
def get_rate_limit_engine() -> AsyncEngine:
    """Counters commit apart while the request holds another connection.

    With one pool, requests at the limit would wait for each other.
    """
    return _create_engine(RATE_LIMIT_POOL_SIZE, RATE_LIMIT_POOL_SIZE)


@cache
def get_session_factory() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(), expire_on_commit=False)


@cache
def get_rate_limit_session_factory() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_rate_limit_engine())


async def get_db() -> AsyncIterator[AsyncSession]:
    async with get_session_factory()() as session:
        yield session


async def close_database() -> None:
    for engine, factory in (
        (get_engine, get_session_factory),
        (get_rate_limit_engine, get_rate_limit_session_factory),
    ):
        if engine.cache_info().currsize:
            await engine().dispose()
            factory.cache_clear()
            engine.cache_clear()

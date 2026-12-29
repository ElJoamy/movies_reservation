"""Requests per client address, with several addresses behind a trusted proxy."""

import asyncio
from collections.abc import AsyncIterator
from datetime import timedelta

import pytest
from httpx import Response
from sqlalchemy import func, select, update

from src.config.database import get_session_factory
from src.config.settings import get_rate_limit_settings
from src.models.user_models import RateLimitCounter
from src.utils.clock import utc_now
from tests.conftest import Client, assert_error

LIMIT = 3


@pytest.fixture
async def guest(
    anonymous: Client, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[Client]:
    monkeypatch.setenv("RATE_LIMIT_IP_MAX_REQUESTS", str(LIMIT))
    get_rate_limit_settings.cache_clear()
    yield anonymous
    get_rate_limit_settings.cache_clear()


async def _login(client: Client, address: str) -> Response:
    body = {"email": "nobody@example.com", "password": "Wrong-1234"}
    headers = {"X-Forwarded-For": address}
    return await client.call("POST", "/auth/login", json=body, headers=headers)


async def test_limit_is_exact_under_parallel_requests(guest: Client) -> None:
    responses = await asyncio.gather(
        *(_login(guest, "203.0.113.1") for _ in range(LIMIT + 4))
    )

    statuses = sorted(response.status_code for response in responses)
    assert statuses == [401] * LIMIT + [429] * 4


async def test_limited_clients_know_when_to_return(guest: Client) -> None:
    for _ in range(LIMIT):
        await _login(guest, "203.0.113.1")
    limited = await _login(guest, "203.0.113.1")
    register = await guest.call(
        "POST", "/auth/register", json={}, headers={"X-Forwarded-For": "203.0.113.1"}
    )
    refresh = await guest.call(
        "POST", "/auth/refresh", headers={"X-Forwarded-For": "203.0.113.1"}
    )

    assert_error(limited, 429, "rate_limited")
    assert 1 <= int(limited.headers["retry-after"]) <= 60
    # Registration shares the counter, and refresh has its own.
    assert register.status_code == 429
    assert refresh.status_code == 401
    assert (await _login(guest, "203.0.113.2")).status_code == 401


async def test_expired_windows_restart_and_are_deleted(guest: Client) -> None:
    for address in ("203.0.113.1", "203.0.113.2"):
        for _ in range(LIMIT + 1):
            await _login(guest, address)
    async with get_session_factory()() as session:
        await session.execute(
            update(RateLimitCounter).values(
                window_started_at=utc_now() - timedelta(days=1)
            )
        )
        await session.commit()

    assert (await _login(guest, "203.0.113.1")).status_code == 401

    async with get_session_factory()() as session:
        total = await session.scalar(select(func.count(RateLimitCounter.bucket_key)))
    # The address, the account, and the account from that address.
    assert total == 3

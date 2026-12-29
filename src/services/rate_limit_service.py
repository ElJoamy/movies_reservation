"""Limits against abuse and guessing, by address and by account.

Uses its own transactions, so a request that fails still counts.
"""

import hashlib
import ipaddress
from datetime import timedelta
from typing import Literal

from src.config.database import get_rate_limit_session_factory
from src.config.settings import (
    get_log_settings,
    get_login_settings,
    get_rate_limit_settings,
)
from src.repositories import rate_limit_repository
from src.utils.clock import utc_now
from src.utils.errors import RateLimitedError
from src.utils.logger import setup_logger

logger = setup_logger(__name__, get_log_settings())

AddressScope = Literal["credentials", "refresh"]


def client_identity(host: str | None) -> str:
    """Address to count. One IPv6 customer controls a whole /64 network."""
    try:
        address = ipaddress.ip_address(host or "")
    except ValueError:
        return "unknown"
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is None:
            return str(ipaddress.ip_network((address, 64), strict=False))
        return str(address.ipv4_mapped)
    return str(address)


def _bucket(scope: str, identity: str) -> str:
    return hashlib.sha256(f"{scope}:{identity}".encode()).hexdigest()


def _address_window() -> timedelta:
    return timedelta(seconds=get_rate_limit_settings().ip_window_seconds)


def _login_window() -> timedelta:
    return timedelta(minutes=get_login_settings().lock_minutes)


async def check_address(scope: AddressScope, host: str | None) -> None:
    await _count(
        scope,
        client_identity(host),
        get_rate_limit_settings().ip_max_requests,
        _address_window(),
    )


async def count_login(account: str, host: str | None) -> None:
    """Count an attempt before checking the password, so parallel ones add up.

    The strict limit is per account and address: somebody else's failures do not
    lock the owner out. A higher one per account stops distributed guessing.
    """
    await _count(
        "login_address",
        f"{account}|{client_identity(host)}",
        get_login_settings().max_attempts,
        _login_window(),
    )
    await _count(
        "login", account, get_login_settings().account_max_attempts, _login_window()
    )


async def clear_login(account: str, host: str | None) -> None:
    await _clear(
        _bucket("login_address", f"{account}|{client_identity(host)}"),
        _bucket("login", account),
    )


async def count_password_check(user_id: str) -> None:
    """A stolen session must not be enough to guess the password."""
    await _count(
        "password", user_id, get_login_settings().max_attempts, _login_window()
    )


async def clear_password_checks(user_id: str) -> None:
    await _clear(_bucket("password", user_id))


async def _count(scope: str, identity: str, limit: int, window: timedelta) -> None:
    now = utc_now()
    async with get_rate_limit_session_factory().begin() as db:
        hits, started_at = await rate_limit_repository.increment(
            db, _bucket(scope, identity), now, window
        )
    if hits == 1:
        # The longest window: a shorter one would delete counters in use.
        oldest = now - max(_address_window(), _login_window())
        async with get_rate_limit_session_factory().begin() as db:
            await rate_limit_repository.purge(db, oldest)
    if hits > limit:
        logger.warning("Rate limit exceeded: scope=%s", scope)
        remaining = (started_at + window - now).total_seconds()
        raise RateLimitedError(retry_after=max(1, round(remaining)))


async def _clear(*bucket_keys: str) -> None:
    async with get_rate_limit_session_factory().begin() as db:
        await rate_limit_repository.reset(db, bucket_keys)

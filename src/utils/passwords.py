"""Argon2 hashing, off the event loop because it is CPU-bound."""

import asyncio
from functools import cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()


@cache
def _dummy_hash() -> str:
    return _hasher.hash("timing-equalizer")


def _verify(password: str, hashed: str | None) -> bool:
    try:
        matches = _hasher.verify(hashed or _dummy_hash(), password)
    except (VerificationError, InvalidHashError):
        return False
    return matches and hashed is not None


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(_hasher.hash, password)


async def verify_password(password: str, hashed: str | None) -> bool:
    """Verify in similar time whether or not the account exists."""
    return await asyncio.to_thread(_verify, password, hashed)

"""Signed tokens of a session.

Both name their session (`sid`), which must still be open in the database, and the
CSRF value that must come back in a header. Their `type` differs, so neither can
replace the other.
"""

import secrets
from dataclasses import dataclass
from datetime import timedelta
from typing import Literal
from uuid import UUID, uuid4

import jwt

from src.config.settings import JwtSettings
from src.utils.clock import utc_now
from src.utils.errors import NotAuthenticatedError

TokenType = Literal["access", "refresh"]
_CLAIMS = ["sub", "sid", "jti", "type", "csrf", "exp", "iat"]


@dataclass(frozen=True)
class TokenClaims:
    user_id: str
    session_id: str
    jti: str
    csrf: str


@dataclass(frozen=True)
class SessionTokens:
    access: str
    refresh: str
    csrf: str


def _encode(
    settings: JwtSettings,
    kind: TokenType,
    user_id: str,
    session_id: str,
    jti: str,
    csrf: str,
    minutes: int,
) -> str:
    now = utc_now()
    return jwt.encode(
        {
            "sub": user_id,
            "sid": session_id,
            "jti": jti,
            "type": kind,
            "csrf": csrf,
            "iat": now,
            "exp": now + timedelta(minutes=minutes),
        },
        settings.secret.get_secret_value(),
        algorithm=settings.algorithm,
    )


def new_jti() -> str:
    return uuid4().hex


def issue_tokens(
    settings: JwtSettings, user_id: str, session_id: str, refresh_jti: str
) -> SessionTokens:
    csrf = secrets.token_urlsafe(32)
    return SessionTokens(
        access=_encode(
            settings,
            "access",
            user_id,
            session_id,
            new_jti(),
            csrf,
            settings.expiration_minutes,
        ),
        refresh=_encode(
            settings,
            "refresh",
            user_id,
            session_id,
            refresh_jti,
            csrf,
            settings.refresh_expiration_minutes,
        ),
        csrf=csrf,
    )


def decode_token(
    settings: JwtSettings, token: str | None, kind: TokenType
) -> TokenClaims:
    if not token:
        raise NotAuthenticatedError
    try:
        payload = jwt.decode(
            token,
            settings.secret.get_secret_value(),
            algorithms=[settings.algorithm],
            options={"require": _CLAIMS},
        )
        if payload["type"] != kind:
            raise NotAuthenticatedError
        return TokenClaims(
            user_id=str(UUID(payload["sub"])),
            session_id=str(UUID(payload["sid"])),
            jti=str(payload["jti"]),
            csrf=str(payload["csrf"]),
        )
    except (jwt.InvalidTokenError, ValueError, TypeError) as error:
        raise NotAuthenticatedError from error


def csrf_matches(claims: TokenClaims, header: str | None) -> bool:
    return secrets.compare_digest(claims.csrf.encode(), (header or "").encode())

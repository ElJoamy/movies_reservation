from fastapi import Response

from src.config.settings import JwtSettings
from src.utils.tokens import SessionTokens

ACCESS_COOKIE = "access_token"
REFRESH_COOKIE = "refresh_token"
CSRF_COOKIE = "csrf_token"
CSRF_HEADER = "X-CSRF-Token"

API_PATH = "/api/v1"
AUTH_PATH = f"{API_PATH}/auth"
_PATHS = {ACCESS_COOKIE: API_PATH, REFRESH_COOKIE: AUTH_PATH, CSRF_COOKIE: "/"}


def set_session_cookies(
    response: Response, tokens: SessionTokens, settings: JwtSettings
) -> None:
    refresh_seconds = settings.refresh_expiration_minutes * 60
    for name, value, max_age in (
        (ACCESS_COOKIE, tokens.access, settings.expiration_minutes * 60),
        (REFRESH_COOKIE, tokens.refresh, refresh_seconds),
        (CSRF_COOKIE, tokens.csrf, refresh_seconds),
    ):
        response.set_cookie(
            name,
            value,
            max_age=max_age,
            path=_PATHS[name],
            secure=settings.cookie_secure,
            samesite=settings.cookie_samesite,
            # The browser client must read the CSRF value to send it back.
            httponly=name != CSRF_COOKIE,
        )
    response.headers["Cache-Control"] = "no-store"


def clear_session_cookies(response: Response, settings: JwtSettings) -> None:
    for name, path in _PATHS.items():
        response.delete_cookie(
            name,
            path=path,
            secure=settings.cookie_secure,
            samesite=settings.cookie_samesite,
            httponly=name != CSRF_COOKIE,
        )

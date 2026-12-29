from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import jwt
import pytest
from pydantic import SecretStr

from src.config.settings import JwtSettings
from src.utils.clock import day_bounds
from src.utils.errors import NotAuthenticatedError
from src.utils.tokens import decode_token, issue_tokens

USER_ID = "3f2b8c1e-7a54-4d0b-9c36-5e1f0a9d2b47"
SESSION_ID = "a81d4f6e-2c93-4b7a-8e15-60f3c7d9be24"
SETTINGS = JwtSettings(secret=SecretStr("s" * 40))


def test_day_bounds_follow_daylight_saving() -> None:
    start, end = day_bounds(date(2030, 3, 31), ZoneInfo("Europe/Madrid"))

    assert start == datetime(2030, 3, 30, 23, tzinfo=UTC)
    assert end - start == timedelta(hours=23)


def _forge(**changes: object) -> str:
    secret = str(changes.pop("secret", "s" * 40))
    claims = {
        "sub": USER_ID,
        "jti": "x",
        "type": "access",
        "sid": SESSION_ID,
        "csrf": "c",
        "iat": datetime.now(UTC),
        "exp": datetime.now(UTC) + timedelta(minutes=1),
    } | changes
    payload = {name: value for name, value in claims.items() if value is not None}
    return jwt.encode(payload, secret, algorithm="HS256")


def test_issued_tokens_round_trip() -> None:
    tokens = issue_tokens(SETTINGS, USER_ID, SESSION_ID, "j" * 32)

    claims = decode_token(SETTINGS, tokens.access, "access")

    assert (claims.user_id, claims.session_id, claims.csrf) == (
        USER_ID,
        SESSION_ID,
        tokens.csrf,
    )
    assert decode_token(SETTINGS, tokens.refresh, "refresh").jti == "j" * 32
    assert decode_token(SETTINGS, _forge(), "access").user_id == USER_ID


@pytest.mark.parametrize(
    "token",
    [
        None,
        "",
        "not-a-token",
        _forge(secret="z" * 40),
        _forge(exp=datetime.now(UTC) - timedelta(seconds=1)),
        _forge(type="refresh"),
        _forge(sub="7"),
        _forge(sid="7"),
        _forge(csrf=None),
        jwt.encode({"sub": USER_ID}, "", algorithm="none"),
    ],
)
def test_invalid_tokens_are_rejected(token: str | None) -> None:
    with pytest.raises(NotAuthenticatedError):
        decode_token(SETTINGS, token, "access")

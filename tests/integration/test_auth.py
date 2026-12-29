import asyncio
from datetime import timedelta

import pytest
from httpx import Response
from sqlalchemy import func, select, update

from src.config.database import get_session_factory
from src.models.user_models import User, UserSession
from src.utils.clock import utc_now
from tests.conftest import (
    PASSWORD,
    Client,
    ClientFactory,
    assert_error,
    registration,
)

LATER = timedelta(minutes=1)


async def test_register_always_creates_a_regular_user(anonymous: Client) -> None:
    body = registration(email="New.User@Example.com")

    user = await anonymous.data("POST", "/auth/register", json=body)

    assert user["role"] == "user"
    assert user["email"] == "new.user@example.com"
    assert "password" not in user
    async with get_session_factory()() as session:
        stored = await session.scalar(select(User.password_hash))
    assert stored and stored.startswith("$argon2")


async def test_register_rejects_role_field(anonymous: Client) -> None:
    response = await anonymous.call(
        "POST", "/auth/register", json=registration(role="admin")
    )

    assert_error(response, 422, "validation_error")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("password", "Short-1"),
        ("password", "no-upper-2580"),
        ("password", "NO-LOWER-2580"),
        ("password", "No-Numbers-Here"),
        ("password", "NoSymbols2580"),
        ("password", "Sequence-1234"),
        ("password", "Sequence-9874"),
        ("email", "someone@mailinator.com"),
        ("email", "not-an-email"),
        ("full_name", "   "),
        ("full_name", "x" * 121),
    ],
)
async def test_register_validates_fields(
    anonymous: Client, field: str, value: str
) -> None:
    response = await anonymous.call(
        "POST", "/auth/register", json=registration(**{field: value})
    )

    assert_error(response, 422, "validation_error")
    assert response.json()["details"][0]["field"] == field
    assert value not in response.text or not value.strip()


async def test_register_rejects_used_email(anonymous: Client) -> None:
    first = registration()
    await anonymous.data("POST", "/auth/register", json=first)

    same_email = registration(email=first["email"].upper())

    assert_error(
        await anonymous.call("POST", "/auth/register", json=same_email),
        409,
        "email_taken",
    )


async def test_login_sets_protected_cookies(user: Client) -> None:
    response = await user.login()

    cookies = {
        header.split("=", 1)[0]: header.lower()
        for header in response.headers.get_list("set-cookie")
    }
    assert "httponly" in cookies["access_token"]
    assert "httponly" in cookies["refresh_token"]
    assert "path=/api/v1/auth" in cookies["refresh_token"]
    assert "httponly" not in cookies["csrf_token"]
    assert all("samesite=strict" in cookie for cookie in cookies.values())


async def test_login_fails_the_same_for_unknown_and_wrong(user: Client) -> None:
    wrong = await user.login("Wrong-2580")
    unknown = await user.call(
        "POST",
        "/auth/login",
        json={"email": "nobody@example.com", "password": PASSWORD},
    )

    assert_error(wrong, 401, "invalid_credentials")
    assert wrong.json() == unknown.json()


async def _attempt(client: Client, email: str, password: str, address: str) -> Response:
    return await client.call(
        "POST",
        "/auth/login",
        json={"email": email, "password": password},
        headers={"X-Forwarded-For": address},
    )


async def test_parallel_failures_block_the_address(user: Client) -> None:
    responses = await asyncio.gather(*(user.login("Wrong-2580") for _ in range(6)))

    assert sorted(r.status_code for r in responses) == [401] * 3 + [429] * 3
    assert_error(await user.login(), 429, "rate_limited")


async def test_failures_of_others_do_not_lock_the_owner_out(user: Client) -> None:
    for _ in range(4):
        await _attempt(user, user.email, "Wrong-2580", "203.0.113.1")

    assert (await user.login()).status_code == 200


async def test_an_account_has_a_limit_for_every_address(user: Client) -> None:
    for number in range(5):
        address = f"203.0.113.{number}"
        response = await _attempt(user, user.email, "Wrong-2580", address)
        assert response.status_code == 401

    response = await _attempt(user, user.email, PASSWORD, "203.0.113.9")
    assert_error(response, 429, "rate_limited")


async def test_unknown_accounts_are_limited_in_the_same_way(anonymous: Client) -> None:
    statuses = [
        (await _attempt(anonymous, "nobody@example.com", "x", "203.0.113.1"))
        for _ in range(4)
    ]

    assert [r.status_code for r in statuses] == [401, 401, 401, 429]


async def test_other_spellings_do_not_avoid_the_limit(user: Client) -> None:
    for email in (user.email, user.email.upper(), user.email.title()):
        await _attempt(user, email, "Wrong-2580", "203.0.113.1")

    response = await _attempt(user, user.email, "Wrong-2580", "203.0.113.1")
    assert_error(response, 429, "rate_limited")


async def test_accents_make_another_email(user: Client) -> None:
    similar = user.email.replace("u", "ú", 1)

    assert_error(
        await _attempt(user, similar, PASSWORD, "203.0.113.1"),
        401,
        "invalid_credentials",
    )
    assert (await user.login()).status_code == 200


async def test_a_stolen_session_cannot_guess_the_password(user: Client) -> None:
    body = {"current_password": "Wrong-2580", "new_password": "Theater-1470"}
    statuses = [
        (await user.call("PUT", "/users/me/password", json=body)).status_code
        for _ in range(4)
    ]

    assert statuses[-1] == 429
    assert 429 not in statuses[:-1]


async def test_successful_login_clears_the_failures(user: Client) -> None:
    for _ in range(2):
        for _ in range(2):
            await user.login("Wrong-2580")
        assert (await user.login()).status_code == 200


async def test_private_endpoints_need_a_session(anonymous: Client) -> None:
    for path in ("/users/me", "/movies", "/billboard", "/reservations"):
        assert_error(await anonymous.call("GET", path), 401, "not_authenticated")


async def test_writes_need_the_csrf_header(user: Client) -> None:
    for value in ("", "another-value"):
        user.http.headers["X-CSRF-Token"] = value
        response = await user.call("PATCH", "/users/me", json={"full_name": "Eva"})
        assert_error(response, 403, "csrf_token_invalid")


async def test_refresh_token_does_not_authenticate_requests(user: Client) -> None:
    refresh = user.http.cookies["refresh_token"]
    user.http.cookies.clear()
    user.http.cookies.set("access_token", refresh)

    assert_error(await user.call("GET", "/users/me"), 401, "not_authenticated")


async def test_refresh_rotates_and_rejects_the_old_token(user: Client) -> None:
    old = user.http.cookies["refresh_token"]
    old_csrf = user.http.headers["X-CSRF-Token"]
    renewed = await user.call("POST", "/auth/refresh")
    assert renewed.status_code == 200
    user.use_csrf(renewed)
    assert (await user.call("GET", "/users/me")).status_code == 200

    user.http.cookies.clear()
    user.http.cookies.set("refresh_token", old)
    replay = await user.call(
        "POST", "/auth/refresh", headers={"X-CSRF-Token": old_csrf}
    )

    assert_error(replay, 401, "not_authenticated")


async def test_only_one_parallel_refresh_wins(user: Client) -> None:
    token = user.http.cookies["refresh_token"]
    user.http.cookies.clear()
    user.http.cookies.set("refresh_token", token)

    responses = await asyncio.gather(
        *(user.call("POST", "/auth/refresh") for _ in range(5))
    )

    assert sorted(item.status_code for item in responses) == [200, 401, 401, 401, 401]


async def test_a_reused_refresh_token_closes_the_session(user: Client) -> None:
    old = user.http.cookies["refresh_token"]
    old_csrf = user.http.headers["X-CSRF-Token"]
    user.use_csrf(await user.call("POST", "/auth/refresh"))
    access = user.http.cookies["access_token"]
    async with get_session_factory()() as session:
        await session.execute(
            update(UserSession).values(last_refreshed_at=utc_now() - LATER)
        )
        await session.commit()

    user.http.cookies.clear()
    user.http.cookies.set("refresh_token", old)
    replay = await user.call(
        "POST", "/auth/refresh", headers={"X-CSRF-Token": old_csrf}
    )
    user.http.cookies.set("access_token", access)

    assert_error(replay, 401, "not_authenticated")
    assert_error(await user.call("GET", "/users/me"), 401, "not_authenticated")


async def test_each_login_is_a_session_and_expired_ones_are_deleted(
    user: Client,
) -> None:
    async def sessions() -> int:
        async with get_session_factory()() as session:
            query = select(func.count()).select_from(UserSession)
            return await session.scalar(query) or 0

    await user.login()
    await user.call("POST", "/auth/refresh")
    assert await sessions() == 2

    async with get_session_factory()() as session:
        await session.execute(update(UserSession).values(expires_at=utc_now() - LATER))
        await session.commit()
    assert_error(await user.call("GET", "/users/me"), 401, "not_authenticated")
    await user.login()
    assert await sessions() == 1


async def test_refresh_needs_the_csrf_header(user: Client) -> None:
    del user.http.headers["X-CSRF-Token"]

    assert_error(await user.call("POST", "/auth/refresh"), 403, "csrf_token_invalid")


async def test_logout_revokes_both_tokens(user: Client) -> None:
    saved = dict(user.http.cookies)

    assert (await user.call("POST", "/auth/logout")).status_code == 204
    assert not dict(user.http.cookies)

    for name in ("access_token", "refresh_token"):
        user.http.cookies.set(name, saved[name])
    assert (await user.call("GET", "/users/me")).status_code == 401
    assert (await user.call("POST", "/auth/refresh")).status_code == 401


async def test_logout_without_session_succeeds(anonymous: Client) -> None:
    assert (await anonymous.call("POST", "/auth/logout")).status_code == 204


async def test_logout_needs_the_csrf_header(user: Client) -> None:
    del user.http.headers["X-CSRF-Token"]

    assert_error(await user.call("POST", "/auth/logout"), 403, "csrf_token_invalid")
    assert (await user.call("GET", "/users/me")).status_code == 200


async def test_password_change_ends_other_sessions(
    user: Client, new_client: ClientFactory
) -> None:
    other = await new_client(None)
    other.email = user.email
    await other.login()

    wrong = await user.call(
        "PUT",
        "/users/me/password",
        json={"current_password": "Wrong-2580", "new_password": "Another-1470"},
    )
    changed = await user.call(
        "PUT",
        "/users/me/password",
        json={"current_password": PASSWORD, "new_password": "Another-1470"},
    )

    assert_error(wrong, 403, "wrong_password")
    assert changed.status_code == 200
    assert (await user.call("GET", "/users/me")).status_code == 200
    assert (await other.call("GET", "/users/me")).status_code == 401
    assert (await other.call("POST", "/auth/refresh")).status_code == 401
    assert (await other.login()).status_code == 401
    assert (await other.login("Another-1470")).status_code == 200


async def test_an_inactive_account_cannot_be_used(user: Client) -> None:
    async def activate(value: bool) -> None:
        async with get_session_factory()() as session:
            await session.execute(update(User).values(is_active=value))
            await session.commit()

    await activate(False)
    assert_error(await user.call("GET", "/users/me"), 401, "not_authenticated")
    assert_error(await user.call("POST", "/auth/refresh"), 401, "not_authenticated")
    assert_error(await user.login(), 401, "invalid_credentials")

    await activate(True)
    assert (await user.login()).status_code == 200

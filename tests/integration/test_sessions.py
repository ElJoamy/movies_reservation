from uuid import uuid4

from sqlalchemy import select

from src.config.database import get_session_factory
from src.models.user_models import UserSession
from tests.conftest import Client, ClientFactory, assert_error

PHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"
)


async def _phone(user: Client, new_client: ClientFactory) -> Client:
    phone = await new_client(None)
    phone.email = user.email
    phone.http.headers.update({"User-Agent": PHONE, "X-Forwarded-For": "203.0.113.7"})
    assert (await phone.login()).status_code == 200
    return phone


async def test_lists_the_device_of_each_session(
    user: Client, new_client: ClientFactory
) -> None:
    phone = await _phone(user, new_client)
    await new_client()

    sessions = await phone.data("GET", "/sessions")

    assert [item["current"] for item in sessions] == [True, False]
    assert {
        name: sessions[0][name]
        for name in ("ip_address", "device_type", "os", "client", "country", "city")
    } == {
        "ip_address": "203.0.113.7",
        "device_type": "mobile",
        "os": "iOS 17.5",
        "client": "Mobile Safari 17.5",
        "country": None,
        "city": None,
    }


async def test_refresh_updates_the_device(user: Client) -> None:
    user.http.headers["X-Forwarded-For"] = "203.0.113.8"
    (before,) = await user.data("GET", "/sessions")

    user.use_csrf(await user.call("POST", "/auth/refresh"))

    (after,) = await user.data("GET", "/sessions")
    assert before["id"] == after["id"]
    assert (before["ip_address"], after["ip_address"]) == ("127.0.0.1", "203.0.113.8")


async def test_a_long_user_agent_is_cut(user: Client) -> None:
    user.http.headers["User-Agent"] = "x" * 5000
    assert (await user.login()).status_code == 200

    async with get_session_factory()() as session:
        query = select(UserSession.user_agent).order_by(UserSession.id.desc()).limit(1)
        assert await session.scalar(query) == "x" * 512


async def test_closes_one_session(user: Client, new_client: ClientFactory) -> None:
    phone = await _phone(user, new_client)
    path = f"/sessions/{(await phone.data('GET', '/sessions'))[0]['id']}"

    assert (await user.call("DELETE", path)).status_code == 204

    assert_error(await phone.call("GET", "/users/me"), 401, "not_authenticated")
    assert_error(await phone.call("POST", "/auth/refresh"), 401, "not_authenticated")
    assert_error(await user.call("DELETE", path), 404, "session_not_found")
    assert len(await user.data("GET", "/sessions")) == 1


async def test_sessions_of_others_do_not_exist(
    user: Client, admin: Client, new_client: ClientFactory
) -> None:
    (own,) = await user.data("GET", "/sessions")
    for other in (admin, await new_client()):
        response = await other.call("DELETE", f"/sessions/{own['id']}")
        assert_error(response, 404, "session_not_found")
        await other.data("POST", "/sessions/revoke-others")

    assert_error(
        await user.call("DELETE", f"/sessions/{uuid4()}"), 404, "session_not_found"
    )
    assert (await user.call("GET", "/users/me")).status_code == 200


async def test_closes_the_other_sessions(
    user: Client, new_client: ClientFactory
) -> None:
    phones = [await _phone(user, new_client) for _ in range(2)]

    assert await user.data("POST", "/sessions/revoke-others") == {"revoked": 2}
    assert await user.data("POST", "/sessions/revoke-others") == {"revoked": 0}

    for phone in phones:
        assert (await phone.call("GET", "/users/me")).status_code == 401
    assert (await user.call("GET", "/users/me")).status_code == 200


async def test_session_endpoints_need_a_session_and_csrf(
    user: Client, anonymous: Client
) -> None:
    assert_error(await anonymous.call("GET", "/sessions"), 401, "not_authenticated")
    del user.http.headers["X-CSRF-Token"]
    for method, path in (("POST", "revoke-others"), ("DELETE", str(uuid4()))):
        response = await user.call(method, f"/sessions/{path}")
        assert_error(response, 403, "csrf_token_invalid")

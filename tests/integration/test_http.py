"""Behaviour shared by every endpoint."""

import logging
from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from sqlalchemy.ext.asyncio import AsyncSession

from src.config.database import get_db, get_session_factory
from src.services.genres import genre_service
from tests.conftest import Client, assert_error


async def test_health_and_readiness(anonymous: Client) -> None:
    for path in ("/health", "/health/ready"):
        response = await anonymous.http.get(path)
        assert response.json() == {"status": "healthy"}


async def test_readiness_fails_without_database(
    app: FastAPI, anonymous: Client
) -> None:
    class Broken:
        async def execute(self, _: object) -> None:
            raise OSError

    app.dependency_overrides[get_db] = Broken
    try:
        response = await anonymous.http.get("/health/ready")
    finally:
        app.dependency_overrides.clear()

    assert_error(response, 503, "database_unavailable")


async def test_security_headers_and_request_id(anonymous: Client) -> None:
    kept = await anonymous.http.get("/health", headers={"X-Request-ID": "abc-1"})
    replaced = await anonymous.http.get("/health", headers={"X-Request-ID": "a b"})

    assert kept.headers["x-request-id"] == "abc-1"
    assert replaced.headers["x-request-id"] != "a b"
    assert kept.headers["x-content-type-options"] == "nosniff"
    assert kept.headers["content-security-policy"].startswith("default-src 'none'")
    assert kept.headers["cache-control"] == "no-store"
    assert "strict-transport-security" not in kept.headers


async def test_unknown_routes_methods_and_hosts(anonymous: Client) -> None:
    assert_error(await anonymous.call("GET", "/nothing"), 404, "not_found")
    assert_error(await anonymous.call("PUT", "/movies"), 405, "method_not_allowed")
    response = await anonymous.http.get("/health", headers={"Host": "evil.example"})
    assert response.status_code == 400


async def test_cors_allows_only_configured_origins(anonymous: Client) -> None:
    async def preflight(origin: str) -> httpx.Response:
        return await anonymous.http.options(
            "/api/v1/reservations",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "X-CSRF-Token",
            },
        )

    allowed = await preflight("http://localhost:3000")
    denied = await preflight("https://evil.example")

    assert allowed.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "access-control-allow-origin" not in denied.headers


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (RuntimeError("secret detail"), 500, "internal_server_error"),
        (
            OperationalError("SELECT", {}, Exception(1213, "Deadlock")),
            503,
            "concurrent_update",
        ),
        (
            OperationalError("SELECT", {}, Exception(2006, "secret detail")),
            503,
            "database_unavailable",
        ),
        (PoolTimeoutError("secret detail"), 503, "database_unavailable"),
        (
            # An unknown column is a bug, not an outage.
            OperationalError("SELECT", {}, Exception(1054, "secret detail")),
            500,
            "internal_server_error",
        ),
        (
            IntegrityError("INSERT", {}, Exception(1062, "secret detail")),
            500,
            "internal_server_error",
        ),
    ],
)
async def test_unexpected_errors_are_sanitized(
    app: FastAPI,
    user: Client,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    status: int,
    code: str,
) -> None:
    async def fail(_: AsyncSession) -> None:
        raise error

    monkeypatch.setattr(genre_service, "list_genres", fail)

    response = await user.call("GET", "/genres")

    assert_error(response, status, code)
    assert "secret detail" not in response.text
    if isinstance(error, DBAPIError):
        assert "secret detail" not in caplog.text
    assert response.headers["x-request-id"]


PREFIX = "/backend/movies-reservation"
DOCS_PAGES = (
    "",
    "/docs",
    "/redoc",
    "/scalar",
    "/rapidoc",
    "/workflows",
    "/openapi.json",
    "/arazzo.json",
)


@pytest.mark.parametrize("page", DOCS_PAGES)
async def test_documentation_needs_credentials(app: FastAPI, page: str) -> None:
    async with AsyncClient(
        transport=ASGITransport(app), base_url="http://testserver"
    ) as http:
        anonymous = await http.get(f"{PREFIX}{page}")
        wrong = await http.get(f"{PREFIX}{page}", auth=("docs", "wrong"))
        allowed = await http.get(f"{PREFIX}{page}", auth=("docs", "docs-password"))

    assert anonymous.status_code == wrong.status_code == 401
    assert anonymous.headers["www-authenticate"].startswith("Basic")
    assert allowed.status_code == 200


async def test_failed_documentation_logins_are_logged(
    anonymous: Client, caplog: pytest.LogCaptureFixture
) -> None:
    await anonymous.http.get(f"{PREFIX}/docs", auth=("docs", "wrong-value"))

    assert f"authentication failed: path={PREFIX}/docs" in caplog.text
    assert "wrong-value" not in caplog.text


@pytest.mark.parametrize("value", ["Bearer x", "Basic %%%", "Basic", "Basic ZG9jcw=="])
async def test_malformed_documentation_credentials_are_rejected(
    anonymous: Client, value: str
) -> None:
    response = await anonymous.http.get(
        f"{PREFIX}/openapi.json", headers={"Authorization": value}
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"].startswith("Basic ")


async def test_the_index_links_to_every_page(anonymous: Client) -> None:
    index = await anonymous.http.get(PREFIX, auth=("docs", "docs-password"))

    for page in DOCS_PAGES[1:]:
        assert f'href="{PREFIX}{page}"' in index.text


@pytest.mark.parametrize("page", ["docs", "scalar", "rapidoc"])
async def test_viewers_send_the_csrf_header(anonymous: Client, page: str) -> None:
    response = await anonymous.http.get(
        f"{PREFIX}/{page}", auth=("docs", "docs-password")
    )

    assert "csrfFor(" in response.text
    assert "X-CSRF-Token" in response.text


async def test_only_the_workflows_page_compiles_webassembly(anonymous: Client) -> None:
    for page in DOCS_PAGES:
        response = await anonymous.http.get(
            f"{PREFIX}{page}", auth=("docs", "docs-password")
        )
        policy = response.headers["content-security-policy"]
        assert ("wasm-unsafe-eval" in policy) == (page == "/workflows")


async def test_browsers_can_read_errors_of_other_origins(
    app: FastAPI, anonymous: Client
) -> None:
    def fail() -> None:
        raise RuntimeError

    origin = {"Origin": "http://localhost:3000"}
    app.dependency_overrides[get_db] = fail
    try:
        broken = await anonymous.http.get("/health/ready", headers=origin)
    finally:
        app.dependency_overrides.clear()
    host = await anonymous.http.get("/health", headers=origin | {"Host": "evil.test"})

    assert (broken.status_code, host.status_code) == (500, 400)
    for response in (broken, host):
        assert response.headers["access-control-allow-origin"] == origin["Origin"]


async def test_database_errors_do_not_contain_values() -> None:
    async with get_session_factory()() as session:
        with pytest.raises(DBAPIError) as failure:
            await session.execute(
                text("SELECT :value FROM missing"), {"value": "ana@x"}
            )

    assert "ana@x" not in str(failure.value)


async def test_each_request_is_logged_without_its_query(
    anonymous: Client, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="src"):
        await anonymous.http.get("/health?email=ana@example.com")

    assert "Request: method=GET path='/health' status=200" in caplog.text
    assert "ana@example.com" not in caplog.text


async def test_large_bodies_are_rejected(anonymous: Client, user: Client) -> None:
    async def chunks() -> AsyncIterator[bytes]:
        for _ in range(5):
            yield b" " * 20_000

    # Sent in chunks, without Content-Length.
    response = await anonymous.call("POST", "/auth/login", content=chunks())
    assert_error(response, 413, "payload_too_large")

    huge = {"photo": ("a.png", b"x" * 3_000_000)}
    response = await user.call("PUT", "/users/me/photo", files=huge)
    assert_error(response, 413, "photo_too_large")

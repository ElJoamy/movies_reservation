import os
import ssl
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr, ValidationError

import src.app as app_module
from src.app import create_app
from src.config.database import connect_args
from src.config.settings import (
    PROJECT_ROOT,
    AppSettings,
    CinemaSettings,
    CorsSettings,
    DatabaseSettings,
    DocsExtraUi,
    Environment,
    JwtSettings,
    LoginSettings,
    LogSettings,
    SwaggerSettings,
    TrustedHostSettings,
    get_database_settings,
    validate_runtime_settings,
)
from src.services.rate_limit_service import client_identity

SAFE: dict[str, Any] = {
    "app": AppSettings(environment=Environment.PRODUCTION),
    "database": DatabaseSettings(user="movies_app", password=SecretStr("a-real-one")),
    "jwt": JwtSettings(secret=SecretStr("x" * 40), cookie_secure=True),
    "swagger": SwaggerSettings(password=SecretStr("a-real-password")),
    "cors": CorsSettings(allowed_origins=["https://example.com"]),
    "trusted_hosts": TrustedHostSettings(allowed_hosts=["api.example.com"]),
}


@pytest.mark.parametrize(
    "environment", [Environment.DEV, Environment.STAGING, Environment.PRODUCTION]
)
def test_safe_deployed_settings_are_accepted(environment: Environment) -> None:
    validate_runtime_settings(**SAFE | {"app": AppSettings(environment=environment)})


@pytest.mark.parametrize(
    ("group", "field", "value", "message"),
    [
        ("database", "user", "root", "DB_USER"),
        ("database", "password", SecretStr(""), "DB_PASSWORD"),
        (
            "jwt",
            "secret",
            SecretStr("local-only-secret-do-not-use-in-production"),
            "JWT_SECRET",
        ),
        ("jwt", "cookie_secure", False, "JWT_COOKIE_SECURE"),
        ("swagger", "password", SecretStr("admin123"), "SWAGGER_PASSWORD"),
        ("trusted_hosts", "allowed_hosts", ["*"], "TRUSTED_HOST_ALLOWED_HOSTS"),
        ("cors", "allowed_origins", ["http://example.com"], "CORS_ALLOWED_ORIGINS"),
        ("app", "trusted_proxies", ["0.0.0.0/0"], "APP_TRUSTED_PROXIES"),
        ("app", "trusted_proxies", ["*"], "APP_TRUSTED_PROXIES"),
    ],
)
def test_deployed_environments_reject_development_values(
    group: str, field: str, value: object, message: str
) -> None:
    unsafe = SAFE[group].model_copy(update={field: value})

    with pytest.raises(ValueError, match=message):
        validate_runtime_settings(**SAFE | {group: unsafe})
    unsafe_values = SAFE | {group: unsafe}
    local = unsafe_values["app"].model_copy(update={"environment": "local"})
    validate_runtime_settings(**unsafe_values | {"app": local})


def test_the_application_checks_its_settings_when_created() -> None:
    with pytest.raises(ValueError, match="JWT_COOKIE_SECURE"):
        create_app(SAFE["app"], jwt_settings=JwtSettings(cookie_secure=False))


async def test_deployed_environments_send_hsts() -> None:
    application = create_app(*SAFE.values())

    async with AsyncClient(
        transport=ASGITransport(application), base_url="https://api.example.com"
    ) as http:
        response = await http.get("/health")

    assert response.headers["strict-transport-security"].startswith("max-age=")


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"APP_ENVIRONMENT": None}, "environment"),
        ({"DB_USER": None}, "user"),
        ({"JWT_SECRET": "leaked-value"}, "JWT_SECRET"),
    ],
)
def test_startup_fails_without_printing_secrets(
    changes: dict[str, str | None], expected: str
) -> None:
    environment = {**os.environ, **changes}
    result = subprocess.run(
        [sys.executable, "-c", "from src.app import create_app; create_app()"],
        env={name: value for name, value in environment.items() if value is not None},
        capture_output=True,
        text=True,
    )

    assert result.returncode != 0
    assert expected in result.stderr
    assert "leaked-value" not in result.stderr


def test_the_server_leaves_logs_and_proxies_to_the_middlewares(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    options: dict[str, Any] = {}
    monkeypatch.setattr(
        app_module.uvicorn, "run", lambda _, **values: options.update(values)
    )

    app_module.main()

    assert options["access_log"] is options["proxy_headers"] is False
    assert options["server_header"] is False


def test_tls_verifies_the_server(monkeypatch: pytest.MonkeyPatch) -> None:
    assert "ssl" not in connect_args()
    authority = Path(ssl.get_default_verify_paths().cafile or "")
    if not authority.is_file():
        import certifi

        authority = Path(certifi.where())
    monkeypatch.setenv("DB_SSL_CA", str(authority))
    get_database_settings.cache_clear()
    try:
        context = connect_args()["ssl"]
    finally:
        get_database_settings.cache_clear()

    assert context.verify_mode is ssl.CERT_REQUIRED
    assert context.check_hostname


@pytest.mark.parametrize(
    ("host", "identity"),
    [
        ("203.0.113.7", "203.0.113.7"),
        ("::ffff:203.0.113.7", "203.0.113.7"),
        ("2001:db8:1:2:3:4:5:6", "2001:db8:1:2::/64"),
        ("not-an-address", "unknown"),
        (None, "unknown"),
    ],
)
def test_addresses_are_grouped_by_client(host: str | None, identity: str) -> None:
    assert client_identity(host) == identity


def test_lists_are_read_from_comma_separated_variables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TRUSTED_HOST_ALLOWED_HOSTS", "a.example, b.example")

    assert TrustedHostSettings().allowed_hosts == ["a.example", "b.example"]


def test_invalid_values_are_rejected() -> None:
    with pytest.raises(ValidationError):
        JwtSettings(secret=SecretStr("short"))
    with pytest.raises(ValidationError):
        JwtSettings(cookie_samesite="none", cookie_secure=False)
    with pytest.raises(ValidationError):
        CinemaSettings(timezone="Mars/Olympus")
    with pytest.raises(ValidationError):
        CinemaSettings(max_seats_per_reservation=10, max_seats_per_user=9)
    with pytest.raises(ValidationError):
        CorsSettings(allowed_origins=["*"])
    with pytest.raises(ValidationError):
        SwaggerSettings(docs_prefix="/api/docs")
    with pytest.raises(ValidationError):
        SwaggerSettings(username=None)
    with pytest.raises(ValidationError):
        LogSettings(filename="../app.log")
    with pytest.raises(ValidationError):
        DatabaseSettings(name="movies`; DROP")
    with pytest.raises(ValidationError):
        JwtSettings(expiration_minutes=30, refresh_expiration_minutes=30)
    with pytest.raises(ValidationError):
        LoginSettings(max_attempts=10, account_max_attempts=9)


async def test_documentation_can_be_disabled() -> None:
    application = create_app(
        swagger_settings=SwaggerSettings(username=None, password=None)
    )

    async with AsyncClient(
        transport=ASGITransport(application), base_url="http://testserver"
    ) as http:
        for path in (
            "/backend/movies-reservation",
            "/backend/movies-reservation/docs",
            "/backend/movies-reservation/openapi.json",
        ):
            assert (await http.get(path)).status_code == 404


def test_production_only_shows_the_extra_pages_it_lists(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SWAGGER_EXTRA_UIS")
    default = SwaggerSettings()
    explicit = SwaggerSettings(extra_uis=[DocsExtraUi.SCALAR])

    assert default.enabled_extra_uis(Environment.LOCAL) == tuple(DocsExtraUi)
    assert default.enabled_extra_uis(Environment.PRODUCTION) == ()
    assert explicit.enabled_extra_uis(Environment.PRODUCTION) == (DocsExtraUi.SCALAR,)


def test_relative_paths_start_at_the_project_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("APP_LOG_DIRECTORY")
    monkeypatch.chdir(tmp_path)

    assert LogSettings().path == PROJECT_ROOT / "logs/app.log"
    assert LogSettings(directory=tmp_path).directory == tmp_path
    assert DatabaseSettings().ssl_ca is None


def test_the_version_matches_the_package() -> None:
    project = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text())["project"]

    assert AppSettings().service_version == project["version"]


@pytest.mark.parametrize(
    ("swagger", "expected"),
    [
        (
            SwaggerSettings(),
            "Swagger UI -> http://localhost:8000/backend/movies-reservation/docs",
        ),
        (SwaggerSettings(username=None, password=None), "documentation disabled"),
    ],
)
async def test_startup_logs_where_the_documentation_is(
    caplog: pytest.LogCaptureFixture, swagger: SwaggerSettings, expected: str
) -> None:
    settings = AppSettings(host="0.0.0.0", port=8000)
    application = create_app(settings, swagger_settings=swagger)

    async with app_module.lifespan(application):
        pass

    assert "environment=test" in caplog.text
    assert expected in caplog.text

"""Typed, environment-backed settings grouped by concern."""

import ipaddress
import os
from enum import StrEnum
from functools import cache
from pathlib import Path
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, available_timezones

from pydantic import (
    BeforeValidator,
    Field,
    SecretStr,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy import URL

PROJECT_ROOT = Path(__file__).resolve().parents[2]
# Public on purpose: a deployed environment refuses to start with them.
LOCAL_JWT_SECRET = "local-only-secret-do-not-use-in-production"  # noqa: S105
LOCAL_SWAGGER_PASSWORD = "admin123"  # noqa: S105
MINIMUM_SECRET_LENGTH = 32


def _split_csv(value: object) -> object:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return value


def _empty_to_none(value: object) -> object:
    return None if isinstance(value, str) and not value.strip() else value


def _from_project_root(value: object) -> object:
    """Resolve relative paths the same way from any working directory."""
    value = _empty_to_none(value)
    return PROJECT_ROOT / value if isinstance(value, str | Path) else value


CsvList = Annotated[list[str], NoDecode, BeforeValidator(_split_csv)]
ProjectPath = Annotated[Path, BeforeValidator(_from_project_root)]
OptionalProjectPath = Annotated[Path | None, BeforeValidator(_from_project_root)]
OptionalStr = Annotated[str | None, BeforeValidator(_empty_to_none)]
OptionalSecret = Annotated[SecretStr | None, BeforeValidator(_empty_to_none)]


def _config(prefix: str) -> SettingsConfigDict:
    return SettingsConfigDict(
        # The same file from any working directory; ENV_FILE selects another one.
        env_file=os.environ.get("ENV_FILE") or PROJECT_ROOT / ".env",
        env_prefix=prefix,
        extra="ignore",
        validate_default=True,
        # Startup errors would otherwise print the rejected secret.
        hide_input_in_errors=True,
    )


class Environment(StrEnum):
    LOCAL = "local"
    TEST = "test"
    DEV = "dev"
    STAGING = "staging"
    PRODUCTION = "production"


class LogLevel(StrEnum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class DocsExtraUi(StrEnum):
    SCALAR = "scalar"
    RAPIDOC = "rapidoc"
    WORKFLOWS = "workflows"


class AppSettings(BaseSettings):
    model_config = _config("APP_")

    service_name: str = Field(
        default="Movies Reservation API", description="Name shown in the API docs"
    )
    service_version: str = Field(
        default="1.0.0", description="Semantic version shown in the API docs"
    )
    service_description: str = Field(
        default="Movies, showtimes and seat reservations of one cinema",
        description="One-line summary shown in the API docs",
    )
    environment: Environment = Field(
        description="Runtime environment. Required, so that a deployment never "
        "falls back to the local rules"
    )
    host: str = Field(default="127.0.0.1", description="Interface used by uvicorn")
    port: int = Field(default=8000, ge=1, le=65535, description="TCP port")
    trusted_proxies: CsvList = Field(
        default_factory=lambda: ["127.0.0.1"],
        description="Proxy addresses or networks whose X-Forwarded-For is believed",
    )
    max_request_body_bytes: int = Field(
        default=65_536,
        ge=1024,
        le=10_000_000,
        description="Largest request body, except the profile photo",
    )
    max_photo_bytes: int = Field(
        default=2_097_152,
        ge=1024,
        le=16_000_000,
        description="Largest profile photo",
    )
    photo_directory: ProjectPath = Field(
        default=Path("data/photos"),
        description="Private folder of the profile photos",
    )
    gzip_minimum_size: int = Field(
        default=1000,
        ge=0,
        le=1_000_000,
        description="Smallest response compressed, in bytes",
    )

    @property
    def is_deployed(self) -> bool:
        return self.environment not in {Environment.LOCAL, Environment.TEST}


class LogSettings(BaseSettings):
    model_config = _config("APP_LOG_")

    level: LogLevel = Field(
        default=LogLevel.INFO, description="Minimum severity logged"
    )
    directory: ProjectPath = Field(
        default=Path("logs"),
        description="Folder of the rotating log files",
    )
    filename: str = Field(
        default="app.log",
        pattern=r"^[A-Za-z0-9._-]+\.log$",
        description="Name of the current log file",
    )
    max_bytes: int = Field(
        default=10_000_000,
        ge=1024,
        le=1_000_000_000,
        description="Size at which the log file rotates",
    )
    backup_count: int = Field(
        default=5, ge=1, le=100, description="Rotated log files kept"
    )

    @property
    def path(self) -> Path:
        return self.directory / self.filename


class DatabaseSettings(BaseSettings):
    model_config = _config("DB_")

    host: str = Field(default="localhost", description="MySQL host")
    port: int = Field(default=3306, ge=1, le=65535, description="MySQL port")
    user: str = Field(
        description="MySQL user; outside local, one limited to this database"
    )
    password: SecretStr = Field(description="MySQL password")
    name: str = Field(
        default="movies_reservation",
        pattern=r"^[A-Za-z0-9_]{1,64}$",
        description="Database name",
    )
    pool_size: int = Field(
        default=10, ge=1, le=200, description="Persistent connections per process"
    )
    max_overflow: int = Field(
        default=10, ge=0, le=200, description="Extra connections during peaks"
    )
    pool_timeout_seconds: int = Field(
        default=10, ge=1, le=60, description="Seconds to wait for a free connection"
    )
    connect_timeout_seconds: int = Field(
        default=10, ge=1, le=60, description="Seconds to wait for MySQL to accept"
    )
    ssl_ca: OptionalProjectPath = Field(
        default=None,
        description="CA certificate (PEM) that enables verified TLS; empty disables it",
    )

    @property
    def url(self) -> URL:
        return URL.create(
            "mysql+aiomysql",
            username=self.user,
            password=self.password.get_secret_value(),
            host=self.host,
            port=self.port,
            database=self.name,
            query={"charset": "utf8mb4"},
        )


class JwtSettings(BaseSettings):
    model_config = _config("JWT_")

    secret: SecretStr = Field(
        default=SecretStr(LOCAL_JWT_SECRET), description="HMAC signing secret"
    )
    algorithm: Literal["HS256", "HS384", "HS512"] = Field(
        default="HS256", description="HMAC signing algorithm"
    )
    expiration_minutes: int = Field(
        default=15, ge=1, le=60, description="Access token lifetime"
    )
    refresh_expiration_minutes: int = Field(
        default=43_200, ge=1, le=129_600, description="Refresh token lifetime"
    )
    cookie_secure: bool = Field(
        default=False, description="Send cookies over HTTPS only"
    )
    cookie_samesite: Literal["strict", "lax", "none"] = Field(
        default="strict", description="SameSite policy of the session cookies"
    )

    @model_validator(mode="after")
    def check_values(self) -> "JwtSettings":
        if len(self.secret.get_secret_value()) < MINIMUM_SECRET_LENGTH:
            raise ValueError(
                f"JWT_SECRET must have at least {MINIMUM_SECRET_LENGTH} characters"
            )
        if self.cookie_samesite == "none" and not self.cookie_secure:
            raise ValueError("SameSite=None cookies require JWT_COOKIE_SECURE=true")
        if self.refresh_expiration_minutes <= self.expiration_minutes:
            raise ValueError(
                "JWT_REFRESH_EXPIRATION_MINUTES must exceed JWT_EXPIRATION_MINUTES"
            )
        return self


class LoginSettings(BaseSettings):
    model_config = _config("LOGIN_")

    max_attempts: int = Field(
        default=5,
        ge=1,
        le=1000,
        description="Failed passwords per account and client address in the window",
    )
    account_max_attempts: int = Field(
        default=50,
        ge=1,
        le=10_000,
        description="Failed logins per account in the window, from every address",
    )
    lock_minutes: int = Field(
        default=15, ge=1, le=1440, description="Window of the failures, in minutes"
    )

    @model_validator(mode="after")
    def check_limits(self) -> "LoginSettings":
        if self.account_max_attempts < self.max_attempts:
            raise ValueError(
                "LOGIN_ACCOUNT_MAX_ATTEMPTS cannot be below LOGIN_MAX_ATTEMPTS"
            )
        return self


class RateLimitSettings(BaseSettings):
    model_config = _config("RATE_LIMIT_")

    ip_max_requests: int = Field(
        default=20,
        ge=1,
        description="Requests per IP and window to login and registration together, "
        "and separately to refresh",
    )
    ip_window_seconds: int = Field(
        default=60, ge=1, le=86_400, description="Length of the window"
    )


class GeoIpSettings(BaseSettings):
    model_config = _config("GEOIP_")

    database_path: OptionalProjectPath = Field(
        default=None,
        description="GeoLite2-City.mmdb file; empty leaves the sessions without place",
    )


class CinemaSettings(BaseSettings):
    model_config = _config("CINEMA_")

    timezone: str = Field(
        default="America/La_Paz",
        description="IANA timezone that defines the cinema's calendar days",
    )
    currency: str = Field(
        default="BOB", pattern=r"^[A-Z]{3}$", description="ISO 4217 currency code"
    )
    cleaning_minutes: int = Field(
        default=15, ge=0, description="Gap required between showtimes in a room"
    )
    minimum_lead_minutes: int = Field(
        default=30, ge=0, description="Notice required to schedule a showtime"
    )
    max_seats_per_reservation: int = Field(
        default=10, ge=1, le=50, description="Seats allowed in one reservation"
    )
    max_seats_per_user: int = Field(
        default=10,
        ge=1,
        le=1300,
        description="Seats that one user can hold in a showtime, in all their "
        "reservations",
    )

    @field_validator("timezone")
    @classmethod
    def known_timezone(cls, value: str) -> str:
        if value not in available_timezones():
            raise ValueError("Unknown IANA timezone")
        return value

    @model_validator(mode="after")
    def check_seat_limits(self) -> "CinemaSettings":
        if self.max_seats_per_user < self.max_seats_per_reservation:
            raise ValueError(
                "CINEMA_MAX_SEATS_PER_USER cannot be lower than "
                "CINEMA_MAX_SEATS_PER_RESERVATION"
            )
        return self

    @property
    def zone(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


class SwaggerSettings(BaseSettings):
    model_config = _config("SWAGGER_")

    docs_prefix: str = Field(
        default="/backend/movies-reservation",
        pattern=r"^(/[A-Za-z0-9_-]+)+$",
        description="Path below which every documentation page lives",
    )
    extra_uis: Annotated[list[DocsExtraUi], NoDecode, BeforeValidator(_split_csv)] = (
        Field(
            default_factory=lambda: list(DocsExtraUi),
            description="Pages besides Swagger UI and ReDoc (scalar, rapidoc, "
            "workflows); in production only when set explicitly",
        )
    )
    username: OptionalSecret = Field(
        default=SecretStr("admin"), description="Basic user of the documentation"
    )
    password: OptionalSecret = Field(
        default=SecretStr(LOCAL_SWAGGER_PASSWORD),
        description="Basic password; leaving both empty disables the documentation",
    )

    @field_validator("docs_prefix")
    @classmethod
    def avoid_api_paths(cls, value: str) -> str:
        if value.split("/")[1] in {"api", "health"}:
            raise ValueError("SWAGGER_DOCS_PREFIX conflicts with an API route")
        return value

    @model_validator(mode="after")
    def check_credentials(self) -> "SwaggerSettings":
        if (self.username is None) != (self.password is None):
            raise ValueError(
                "SWAGGER_USERNAME and SWAGGER_PASSWORD must be set together"
            )
        return self

    @property
    def credentials(self) -> tuple[str, str] | None:
        if self.username is None or self.password is None:
            return None
        return self.username.get_secret_value(), self.password.get_secret_value()

    def enabled_extra_uis(self, environment: Environment) -> tuple[DocsExtraUi, ...]:
        # Production never inherits the default; the variable must be set.
        if (
            environment is Environment.PRODUCTION
            and "extra_uis" not in self.model_fields_set
        ):
            return ()
        return tuple(dict.fromkeys(self.extra_uis))


class CorsSettings(BaseSettings):
    model_config = _config("CORS_")

    allowed_origins: CsvList = Field(
        default_factory=lambda: ["http://localhost:3000"],
        description="Browser origins allowed to call the API with cookies",
    )

    @field_validator("allowed_origins")
    @classmethod
    def reject_wildcard(cls, value: list[str]) -> list[str]:
        # With cookies, a wildcard would let any site read user data.
        if "*" in value:
            raise ValueError("CORS_ALLOWED_ORIGINS must list explicit origins")
        return value


class TrustedHostSettings(BaseSettings):
    model_config = _config("TRUSTED_HOST_")

    allowed_hosts: CsvList = Field(
        default_factory=lambda: ["localhost", "127.0.0.1"],
        min_length=1,
        description="Accepted Host header values",
    )


class SeedSettings(BaseSettings):
    model_config = _config("SEED_ADMIN_")

    email: OptionalStr = Field(default=None, description="Initial admin email")
    password: OptionalSecret = Field(default=None, description="Initial admin password")
    full_name: str = Field(default="Initial Admin", description="Initial admin name")


@cache
def get_app_settings() -> AppSettings:
    return AppSettings()


@cache
def get_log_settings() -> LogSettings:
    return LogSettings()


@cache
def get_database_settings() -> DatabaseSettings:
    return DatabaseSettings()


@cache
def get_jwt_settings() -> JwtSettings:
    return JwtSettings()


@cache
def get_login_settings() -> LoginSettings:
    return LoginSettings()


@cache
def get_rate_limit_settings() -> RateLimitSettings:
    return RateLimitSettings()


@cache
def get_geoip_settings() -> GeoIpSettings:
    return GeoIpSettings()


@cache
def get_cinema_settings() -> CinemaSettings:
    return CinemaSettings()


@cache
def get_swagger_settings() -> SwaggerSettings:
    return SwaggerSettings()


@cache
def get_cors_settings() -> CorsSettings:
    return CorsSettings()


@cache
def get_trusted_host_settings() -> TrustedHostSettings:
    return TrustedHostSettings()


@cache
def get_seed_settings() -> SeedSettings:
    return SeedSettings()


def _trusts_everyone(proxy: str) -> bool:
    try:
        return proxy == "*" or ipaddress.ip_network(proxy).prefixlen == 0
    except ValueError:
        return False


def validate_runtime_settings(
    *,
    app: AppSettings,
    database: DatabaseSettings,
    jwt: JwtSettings,
    swagger: SwaggerSettings,
    cors: CorsSettings,
    trusted_hosts: TrustedHostSettings,
) -> None:
    """Refuse to start a deployed environment with development values."""
    if not app.is_deployed:
        return
    checks = {
        "DB_USER cannot be root": database.user == "root",
        "DB_PASSWORD cannot be empty": not database.password.get_secret_value(),
        "JWT_SECRET uses the local default": (
            jwt.secret.get_secret_value() == LOCAL_JWT_SECRET
        ),
        "JWT_COOKIE_SECURE must be true": not jwt.cookie_secure,
        "SWAGGER_PASSWORD uses the local default": (
            swagger.password is not None
            and swagger.password.get_secret_value() == LOCAL_SWAGGER_PASSWORD
        ),
        "TRUSTED_HOST_ALLOWED_HOSTS cannot contain *": (
            "*" in trusted_hosts.allowed_hosts
        ),
        "CORS_ALLOWED_ORIGINS must use https": not all(
            origin.startswith("https://") for origin in cors.allowed_origins
        ),
        "APP_TRUSTED_PROXIES cannot trust every address": any(
            _trusts_everyone(proxy) for proxy in app.trusted_proxies
        ),
    }
    problems = [problem for problem, found in checks.items() if found]
    if problems:
        raise ValueError(f"Unsafe {app.environment} settings: " + "; ".join(problems))

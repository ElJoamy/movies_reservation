"""FastAPI dependencies: database session, limits and authorization."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request, Security
from fastapi.security import APIKeyCookie
from sqlalchemy.ext.asyncio import AsyncSession

from src.config.database import get_db
from src.models.user_models import Role, User, UserSession
from src.services import rate_limit_service
from src.services.auth import session_service
from src.utils.cookies import ACCESS_COOKIE, CSRF_HEADER, REFRESH_COOKIE
from src.utils.device_info import DeviceInfo, get_device_info
from src.utils.errors import AdminRequiredError, CsrfError
from src.utils.tokens import csrf_matches

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

access_cookie = APIKeyCookie(
    name=ACCESS_COOKIE,
    scheme_name="accessCookie",
    description="HttpOnly cookie set by `POST /api/v1/auth/login`",
    auto_error=False,
)
refresh_cookie = APIKeyCookie(
    name=REFRESH_COOKIE,
    scheme_name="refreshCookie",
    description="HttpOnly cookie sent only to `/api/v1/auth`",
    auto_error=False,
)

DbSession = Annotated[AsyncSession, Depends(get_db)]
Device = Annotated[DeviceInfo, Depends(get_device_info)]
RefreshToken = Annotated[str | None, Security(refresh_cookie)]


def _client_host(request: Request) -> str | None:
    # X-Forwarded-For was already applied when it came from a trusted proxy.
    return request.client.host if request.client else None


ClientHost = Annotated[str | None, Depends(_client_host)]


async def limit_credentials(host: ClientHost) -> None:
    await rate_limit_service.check_address("credentials", host)


async def limit_refresh(host: ClientHost) -> None:
    """Counted apart: renewals of an office must not block its logins."""
    await rate_limit_service.check_address("refresh", host)


@dataclass(frozen=True, slots=True)
class AuthContext:
    user: User
    session: UserSession


async def require_auth(
    request: Request,
    db: DbSession,
    token: Annotated[str | None, Security(access_cookie)],
) -> AuthContext:
    """Authenticate the cookie and require the CSRF header on writes."""
    user, session, claims = await session_service.authenticate(db, token)
    if request.method not in SAFE_METHODS and not csrf_matches(
        claims, request.headers.get(CSRF_HEADER)
    ):
        raise CsrfError
    return AuthContext(user, session)


CurrentAuth = Annotated[AuthContext, Depends(require_auth)]


def get_current_user(auth: CurrentAuth) -> User:
    return auth.user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_admin_user(user: CurrentUser) -> User:
    if user.role is not Role.ADMIN:
        raise AdminRequiredError
    return user


AdminUser = Annotated[User, Depends(get_admin_user)]

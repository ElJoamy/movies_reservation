"""Session lifecycle: login, validation, renewal with rotation, list and close."""

from dataclasses import asdict
from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from src.config.settings import get_jwt_settings, get_log_settings
from src.models.base import new_public_id
from src.models.user_models import User, UserSession
from src.repositories import session_repository, user_repository
from src.services import rate_limit_service
from src.utils.clock import utc_now
from src.utils.device_info import DeviceInfo
from src.utils.errors import (
    CsrfError,
    InvalidCredentialsError,
    NotAuthenticatedError,
    SessionNotFoundError,
)
from src.utils.logger import setup_logger
from src.utils.passwords import verify_password
from src.utils.tokens import (
    SessionTokens,
    TokenClaims,
    TokenType,
    csrf_matches,
    decode_token,
    issue_tokens,
    new_jti,
)

logger = setup_logger(__name__, get_log_settings())

# Two tabs that refresh together are not theft; a later replay is.
_PARALLEL_REFRESH_GRACE = timedelta(seconds=10)


async def login(
    db: AsyncSession, email: str, password: str, host: str | None, device: DeviceInfo
) -> tuple[User, SessionTokens]:
    account = email.lower()
    user = await user_repository.get_by_email(db, account)
    await rate_limit_service.count_login(account, host)
    # Also computed without a user, so that the time does not reveal it.
    valid = await verify_password(password, user.password_hash if user else None)
    if user is None:
        raise InvalidCredentialsError
    if not valid:
        logger.warning("Login failed: user=%s", user.public_id)
        raise InvalidCredentialsError

    # The password may have changed while this one was being verified.
    verified_version = user.credentials_version
    locked = await user_repository.lock(db, user.public_id)
    if (
        locked is None
        or not locked.is_active
        or locked.credentials_version != verified_version
    ):
        raise InvalidCredentialsError
    await rate_limit_service.clear_login(account, host)
    await session_repository.purge_expired(db, locked.id)
    tokens = open_session(db, locked, device)
    await db.commit()
    logger.info("Login: user=%s", locked.public_id)
    return locked, tokens


def open_session(db: AsyncSession, user: User, device: DeviceInfo) -> SessionTokens:
    """Add a session of the user. The caller commits."""
    session = UserSession(
        public_id=new_public_id(),
        user_id=user.id,
        refresh_jti=new_jti(),
        expires_at=utc_now() + _lifetime(),
        **asdict(device),
    )
    db.add(session)
    return _issue(user, session)


def _lifetime() -> timedelta:
    return timedelta(minutes=get_jwt_settings().refresh_expiration_minutes)


def _issue(user: User, session: UserSession) -> SessionTokens:
    return issue_tokens(
        get_jwt_settings(), user.public_id, session.public_id, session.refresh_jti
    )


async def authenticate(
    db: AsyncSession, token: str | None
) -> tuple[User, UserSession, TokenClaims]:
    return await _validate(db, token, "access")


async def _validate(
    db: AsyncSession, token: str | None, kind: TokenType
) -> tuple[User, UserSession, TokenClaims]:
    claims = decode_token(get_jwt_settings(), token, kind)
    found = await session_repository.get_active_with_user(
        db, claims.session_id, claims.user_id
    )
    if found is None:
        raise NotAuthenticatedError
    session, user = found
    return user, session, claims


async def refresh_session(
    db: AsyncSession, token: str | None, csrf: str | None, device: DeviceInfo
) -> tuple[User, SessionTokens]:
    user, _, claims = await _validate(db, token, "refresh")
    if not csrf_matches(claims, csrf):
        raise CsrfError
    # Parallel refreshes wait here, so only the first one finds its token current.
    session = await session_repository.lock_active(db, claims.session_id)
    if session is None:
        raise NotAuthenticatedError
    now = utc_now()
    if claims.jti != session.refresh_jti:
        recent = now - session.last_refreshed_at <= _PARALLEL_REFRESH_GRACE
        if claims.jti != session.previous_refresh_jti or not recent:
            session.revoked_at = now
            await db.commit()
            logger.warning(
                "Refresh token reused, session closed: user=%s", user.public_id
            )
        raise NotAuthenticatedError

    session.previous_refresh_jti = session.refresh_jti
    session.refresh_jti = new_jti()
    session.last_refreshed_at = now
    session.expires_at = now + _lifetime()
    for name, value in asdict(device).items():
        setattr(session, name, value)
    await db.commit()
    return user, _issue(user, session)


async def logout(
    db: AsyncSession, access: str | None, refresh: str | None, csrf: str | None
) -> None:
    """Close the session of whichever token is still valid."""
    kinds: tuple[tuple[str | None, TokenType], ...] = (
        (access, "access"),
        (refresh, "refresh"),
    )
    for token, kind in kinds:
        try:
            user, _, claims = await _validate(db, token, kind)
        except NotAuthenticatedError:
            continue
        if not csrf_matches(claims, csrf):
            raise CsrfError
        await session_repository.revoke(db, user.id, claims.session_id)
    await db.commit()


async def list_sessions(db: AsyncSession, user: User) -> list[UserSession]:
    return await session_repository.list_active(db, user.id)


async def revoke_session(db: AsyncSession, user: User, session_id: str) -> None:
    if not await session_repository.revoke(db, user.id, session_id):
        raise SessionNotFoundError
    await db.commit()
    logger.info("Session closed: user=%s", user.public_id)


async def revoke_other_sessions(
    db: AsyncSession, user: User, current_session_id: str
) -> int:
    count = await session_repository.revoke_all(
        db, user.id, except_session_id=current_session_id
    )
    await db.commit()
    logger.info("Other sessions closed: user=%s count=%s", user.public_id, count)
    return count

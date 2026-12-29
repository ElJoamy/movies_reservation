"""Profile, photo, password and role of the users."""

from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from src.config.settings import get_app_settings, get_log_settings
from src.models.user_models import Role, User
from src.repositories import session_repository, user_repository
from src.schemas.common.pagination import PageParams
from src.schemas.users.requests import PasswordChangeRequest, ProfileUpdateRequest
from src.services import rate_limit_service
from src.services.auth import session_service
from src.utils import photos
from src.utils.device_info import DeviceInfo
from src.utils.errors import (
    AdminRequiredError,
    NotAuthenticatedError,
    OwnRoleChangeError,
    PhotoNotFoundError,
    PhotoTooLargeError,
    UserNotFoundError,
    WrongPasswordError,
)
from src.utils.logger import setup_logger
from src.utils.passwords import hash_password, verify_password
from src.utils.tokens import SessionTokens

logger = setup_logger(__name__, get_log_settings())


async def update_profile(
    db: AsyncSession, user: User, request: ProfileUpdateRequest
) -> User:
    for name, value in request.changes().items():
        setattr(user, name, value)
    await db.commit()
    return user


async def set_photo(db: AsyncSession, user: User, content: bytes) -> User:
    if len(content) > get_app_settings().max_photo_bytes:
        raise PhotoTooLargeError
    filename = await photos.save_photo(content)
    try:
        owner = await _lock_owner(db, user)
        previous, owner.photo_filename = owner.photo_filename, filename
        await db.commit()
    except Exception:
        await photos.delete_photo(filename)
        raise
    await photos.delete_photo(previous)
    return owner


async def _lock_owner(db: AsyncSession, user: User) -> User:
    """Of two uploads at once, each one deletes the file that it replaces."""
    owner = await user_repository.lock(db, user.public_id)
    if owner is None:
        raise NotAuthenticatedError
    return owner


async def delete_photo(db: AsyncSession, user: User) -> None:
    owner = await _lock_owner(db, user)
    previous, owner.photo_filename = owner.photo_filename, None
    await db.commit()
    await photos.delete_photo(previous)


async def get_photo_path(db: AsyncSession, viewer: User, user_id: str) -> Path:
    if viewer.public_id != user_id and viewer.role is not Role.ADMIN:
        raise PhotoNotFoundError
    user = await user_repository.get(db, user_id)
    if user is None or user.photo_filename is None:
        raise PhotoNotFoundError
    path = photos.photo_path(user.photo_filename)
    if not path.is_file():
        logger.error("Photo file missing: user=%s", user.public_id)
        raise PhotoNotFoundError
    return path


async def search_users(
    db: AsyncSession, params: PageParams, search: str | None, role: Role | None
) -> tuple[list[User], int]:
    return await user_repository.search(db, params, search, role)


async def change_role(
    db: AsyncSession, actor_id: str, user_id: str, role: Role
) -> User:
    if actor_id == user_id:
        raise OwnRoleChangeError
    # With every admin locked, two admins cannot demote each other at once,
    # so at least one always remains.
    admins = await user_repository.lock_admins(db)
    if actor_id not in {admin.public_id for admin in admins}:
        raise AdminRequiredError
    user = await user_repository.lock(db, user_id)
    if user is None:
        raise UserNotFoundError
    user.role = role
    await db.commit()
    logger.info("Role changed: user=%s role=%s by=%s", user_id, role, actor_id)
    return user


async def change_password(
    db: AsyncSession, user_id: str, request: PasswordChangeRequest, device: DeviceInfo
) -> tuple[User, SessionTokens]:
    await rate_limit_service.count_password_check(user_id)
    user = await user_repository.lock(db, user_id)
    if user is None:
        raise NotAuthenticatedError
    current = request.current_password.get_secret_value()
    if not await verify_password(current, user.password_hash):
        logger.warning("Password change failed: user=%s", user.public_id)
        raise WrongPasswordError
    await rate_limit_service.clear_password_checks(user_id)
    user.password_hash = await hash_password(request.new_password)
    user.credentials_version += 1
    # Every session ends, also this one: its tokens could have been stolen.
    await session_repository.revoke_all(db, user.id)
    tokens = session_service.open_session(db, user, device)
    await db.commit()
    logger.info("Password changed: user=%s", user.public_id)
    return user, tokens

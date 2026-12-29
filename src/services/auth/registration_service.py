"""Creation of accounts, with a unique email."""

from sqlalchemy.ext.asyncio import AsyncSession

from src.config.settings import get_log_settings
from src.models.user_models import Role, User
from src.schemas.auth.requests import RegisterRequest
from src.services.unique_keys import flush_unique
from src.utils.errors import EmailTakenError
from src.utils.logger import setup_logger
from src.utils.passwords import hash_password

logger = setup_logger(__name__, get_log_settings())


async def register_user(
    db: AsyncSession, request: RegisterRequest, role: Role = Role.USER
) -> User:
    values = request.model_dump(exclude={"password"})
    hashed = await hash_password(request.password)
    user = User(**values, password_hash=hashed, role=role)
    db.add(user)
    await flush_unique(db, EmailTakenError)
    await db.commit()
    logger.info("User registered: user=%s role=%s", user.public_id, role)
    return user

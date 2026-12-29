"""Accounts, and what the API stores to protect them."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import BigInteger, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base import ASCII, Base, Timestamp, enum_column, new_public_id
from src.utils.clock import utc_now


class Role(StrEnum):
    USER = "user"
    ADMIN = "admin"


class User(Base):
    """An account. Outside the database it is always known by its `public_id`."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    public_id: Mapped[str] = mapped_column(
        String(36, collation=ASCII), unique=True, default=new_public_id
    )
    # Accent-sensitive: `josé@` must never match the account of `jose@`. The
    # application always writes and searches it in lower case.
    email: Mapped[str] = mapped_column(
        String(254, collation="utf8mb4_bin"), unique=True
    )
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    # Bumped when the password changes: a login that started before cannot finish.
    credentials_version: Mapped[int] = mapped_column(default=1)
    role: Mapped[Role] = mapped_column(enum_column(Role), default=Role.USER)
    # A file of APP_PHOTO_DIRECTORY; NULL means that there is no photo.
    photo_filename: Mapped[str | None] = mapped_column(String(64))
    # An inactive account cannot log in, and its sessions stop working.
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(Timestamp, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        Timestamp, default=utc_now, onupdate=utc_now
    )


class UserSession(Base):
    """One signed-in device. Refresh rotation updates the row in place."""

    __tablename__ = "user_sessions"
    __table_args__ = (
        Index("ix_user_sessions_active", "user_id", "revoked_at", "expires_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    public_id: Mapped[str] = mapped_column(
        String(36, collation=ASCII), unique=True, default=new_public_id
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # The only refresh token that still works, and the one that it replaced.
    refresh_jti: Mapped[str] = mapped_column(String(32, collation=ASCII))
    previous_refresh_jti: Mapped[str | None] = mapped_column(
        String(32, collation=ASCII)
    )
    created_at: Mapped[datetime] = mapped_column(Timestamp, default=utc_now)
    last_refreshed_at: Mapped[datetime] = mapped_column(Timestamp, default=utc_now)
    expires_at: Mapped[datetime] = mapped_column(Timestamp, index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(Timestamp)
    ip_address: Mapped[str | None] = mapped_column(String(45))
    country_code: Mapped[str | None] = mapped_column(String(2))
    country: Mapped[str | None] = mapped_column(String(100))
    city: Mapped[str | None] = mapped_column(String(100))
    user_agent: Mapped[str | None] = mapped_column(String(512))
    device_type: Mapped[str | None] = mapped_column(String(20))
    os_name: Mapped[str | None] = mapped_column(String(100))
    os_version: Mapped[str | None] = mapped_column(String(50))
    client_name: Mapped[str | None] = mapped_column(String(100))
    client_version: Mapped[str | None] = mapped_column(String(50))


class RateLimitCounter(Base):
    """Requests of one client in its current window, shared by every process."""

    __tablename__ = "rate_limit_counters"

    # SHA-256 of the scope and the address: the table does not store addresses.
    bucket_key: Mapped[str] = mapped_column(
        String(64, collation=ASCII), primary_key=True
    )
    hits: Mapped[int]
    window_started_at: Mapped[datetime] = mapped_column(Timestamp, index=True)

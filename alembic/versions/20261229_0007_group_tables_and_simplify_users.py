"""group the tables of the cinema, simplify users and describe sessions

The tables of the cinema get the prefix `cinema_`. Users keep one name and lose the
nickname, phone and country. Photos leave the database for the photo folder. Sessions
get their device and place.

The downgrade cannot recover the nickname, phone and country: it fills them with
placeholders.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-29 21:00:00
"""

import io
from collections.abc import Sequence

import sqlalchemy as sa
from PIL import Image
from sqlalchemy.dialects import mysql

from alembic import op
from src.utils.errors import InvalidPhotoError
from src.utils.photos import erase_photo, photo_path, store_photo

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = (
    "genres",
    "movies",
    "movie_genres",
    "auditoriums",
    "auditorium_seats",
    "showtimes",
)
# Table without prefix, and name of the index after it.
INDEXES = (
    ("auditorium_seats", "uq", "position"),
    ("showtimes", "ix", "auditorium"),
    ("showtimes", "ix", "starts_at"),
)
CHECKS = (
    ("movies", "duration", "duration_minutes > 0"),
    ("auditoriums", "row_count", "row_count BETWEEN 1 AND 26"),
    ("auditoriums", "seats_per_row", "seats_per_row BETWEEN 1 AND 50"),
    ("showtimes", "period", "ends_at > starts_at"),
    ("showtimes", "price", "price >= 0"),
)
FULL_NAME = "CONCAT(TRIM(name), ' ', TRIM(lastname))"
MAX_FULL_NAME = 120
DEVICE_COLUMNS = (
    ("ip_address", 45),
    ("country_code", 2),
    ("country", 100),
    ("city", 100),
    ("user_agent", 512),
    ("device_type", 20),
    ("os_name", 100),
    ("os_version", 50),
    ("client_name", 100),
    ("client_version", 50),
)


def upgrade() -> None:
    _reject_long_names()
    photos = _export_photos()

    _rename_tables("", "cinema_")
    op.execute(
        f"ALTER TABLE users ADD full_name VARCHAR({MAX_FULL_NAME}) AFTER email, "
        "ADD photo_filename VARCHAR(64) AFTER role, "
        "ADD is_active BOOL NOT NULL DEFAULT 1 AFTER photo_filename"
    )
    op.execute(f"UPDATE users SET full_name = {FULL_NAME}")
    for user_id, filename in photos.items():
        op.execute(
            sa.text(
                "UPDATE users SET photo_filename = :name WHERE id = :id"
            ).bindparams(name=filename, id=user_id)
        )
    op.execute(
        f"ALTER TABLE users MODIFY full_name VARCHAR({MAX_FULL_NAME}) NOT NULL, "
        "ALTER is_active DROP DEFAULT, DROP INDEX uq_users_phone, DROP COLUMN name, "
        "DROP COLUMN lastname, DROP COLUMN nickname, DROP COLUMN country_code, "
        "DROP COLUMN phone_number, DROP COLUMN country"
    )
    op.drop_table("user_photos")

    for name, length in DEVICE_COLUMNS:
        op.add_column("user_sessions", sa.Column(name, sa.String(length)))
    op.create_index("ix_user_sessions_expires_at", "user_sessions", ["expires_at"])


def downgrade() -> None:
    _reject_inactive_users()
    op.drop_index("ix_user_sessions_expires_at", "user_sessions")
    for name, _ in DEVICE_COLUMNS:
        op.drop_column("user_sessions", name)

    op.create_table(
        "user_photos",
        sa.Column("user_id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("content", mysql.LONGBLOB(), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
    )
    _import_photos()
    op.execute(
        "ALTER TABLE users ADD name VARCHAR(100) AFTER role, "
        "ADD lastname VARCHAR(100) AFTER name, "
        "ADD nickname VARCHAR(50) AFTER lastname, "
        "ADD country_code VARCHAR(6) AFTER nickname, "
        "ADD phone_number VARCHAR(20) AFTER country_code, "
        "ADD country VARCHAR(100) AFTER phone_number"
    )
    # The first word is the name. The phone only has to be valid and unique.
    op.execute(
        "UPDATE users SET name = LEFT(SUBSTRING_INDEX(full_name, ' ', 1), 100), "
        "lastname = COALESCE(NULLIF(LEFT(TRIM(SUBSTRING(full_name, "
        "CHAR_LENGTH(SUBSTRING_INDEX(full_name, ' ', 1)) + 1)), 100), ''), '-'), "
        "nickname = LEFT(SUBSTRING_INDEX(full_name, ' ', 1), 50), "
        "country_code = '+0', phone_number = LPAD(id, 15, '0'), country = '-'"
    )
    op.execute(
        "ALTER TABLE users MODIFY name VARCHAR(100) NOT NULL, "
        "MODIFY lastname VARCHAR(100) NOT NULL, MODIFY nickname VARCHAR(50) NOT NULL, "
        "MODIFY country_code VARCHAR(6) NOT NULL, "
        "MODIFY phone_number VARCHAR(20) NOT NULL, "
        "MODIFY country VARCHAR(100) NOT NULL, DROP COLUMN full_name, "
        "DROP COLUMN photo_filename, DROP COLUMN is_active, "
        "ADD UNIQUE INDEX uq_users_phone (country_code, phone_number)"
    )
    _rename_tables("cinema_", "")


def _rename_tables(old: str, new: str) -> None:
    """MySQL also updates the foreign keys that point to them."""
    pairs = ", ".join(f"{old}{table} TO {new}{table}" for table in TABLES)
    op.execute(f"RENAME TABLE {pairs}")
    for table, prefix, purpose in INDEXES:
        op.execute(
            f"ALTER TABLE {new}{table} RENAME INDEX "
            f"{prefix}_{old}{table}_{purpose} TO {prefix}_{new}{table}_{purpose}"
        )
    for table, purpose, rule in CHECKS:
        op.drop_constraint(f"ck_{old}{table}_{purpose}", new + table, type_="check")
        op.create_check_constraint(f"ck_{new}{table}_{purpose}", new + table, rule)


def _reject_long_names() -> None:
    """Fail before any DDL, because MySQL cannot roll it back."""
    count = op.get_bind().scalar(
        sa.text(
            f"SELECT COUNT(*) FROM users WHERE CHAR_LENGTH({FULL_NAME}) "
            f"> {MAX_FULL_NAME}"
        )
    )
    if count:
        raise RuntimeError(
            f"Fix this data before upgrading: {count} users whose name and last name "
            f"exceed {MAX_FULL_NAME} characters"
        )


def _reject_inactive_users() -> None:
    count = op.get_bind().scalar(
        sa.text("SELECT COUNT(*) FROM users WHERE NOT is_active")
    )
    if count:
        raise RuntimeError(
            f"{count} inactive users could log in again after the downgrade; "
            "delete them or activate them first"
        )


def _export_photos() -> dict[int, str]:
    """Write the files before any DDL, one photo in memory at a time."""
    connection = op.get_bind()
    files: dict[int, str] = {}
    unreadable = 0
    for user_id in connection.scalars(sa.text("SELECT user_id FROM user_photos")).all():
        content = connection.scalar(
            sa.text("SELECT content FROM user_photos WHERE user_id = :id"),
            {"id": user_id},
        )
        try:
            files[user_id] = store_photo(content)
        except InvalidPhotoError:
            unreadable += 1
    if unreadable:
        for filename in files.values():
            erase_photo(filename)
        raise RuntimeError(
            f"Fix this data before upgrading: {unreadable} photos that are not JPEG, "
            "PNG or WebP; delete their rows of user_photos"
        )
    return files


def _import_photos() -> None:
    connection = op.get_bind()
    rows = connection.execute(
        sa.text(
            "SELECT id, photo_filename, updated_at FROM users "
            "WHERE photo_filename IS NOT NULL"
        )
    ).all()
    for user_id, filename, updated_at in rows:
        path = photo_path(filename)
        if not path.is_file():
            continue
        # The previous version does not know WebP.
        content = io.BytesIO()
        with Image.open(path) as image:
            image.save(content, format="PNG")
        connection.execute(
            sa.text("INSERT INTO user_photos VALUES (:id, :content, :updated_at)"),
            {"id": user_id, "content": content.getvalue(), "updated_at": updated_at},
        )

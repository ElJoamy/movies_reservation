"""Baseline: schema created by the application before Alembic.

Databases that already have these tables are adopted with
`alembic stamp 0001` instead of running this revision.

Revision ID: 0001
Revises:
"""

from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels = None
depends_on = None

OPTIONS: dict[str, Any] = {
    "mysql_charset": "utf8mb4",
    "mysql_collate": "utf8mb4_unicode_ci",
}
NOW = sa.text("CURRENT_TIMESTAMP")
NOW_ON_UPDATE = sa.text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP")


def _id() -> sa.Column[Any]:
    return sa.Column("id", sa.Integer, primary_key=True, autoincrement=True)


def _created() -> sa.Column[Any]:
    return sa.Column("created_at", sa.TIMESTAMP, server_default=NOW, nullable=False)


def _updated() -> sa.Column[Any]:
    return sa.Column(
        "updated_at", sa.TIMESTAMP, server_default=NOW_ON_UPDATE, nullable=False
    )


def _parent(name: str, target: str) -> sa.Column[Any]:
    return sa.Column(
        name, sa.Integer, sa.ForeignKey(target, ondelete="CASCADE"), nullable=False
    )


def upgrade() -> None:
    op.create_table(
        "user",
        _id(),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("lastname", sa.String(100), nullable=False),
        sa.Column("nickname", sa.String(50), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("password", sa.String(255), nullable=False),
        sa.Column("country_code", sa.String(6), nullable=False),
        sa.Column("phone_number", sa.String(20), nullable=False),
        sa.Column("country", sa.String(100), nullable=False),
        sa.Column("profile_photo", mysql.LONGBLOB),
        sa.Column("user_role", sa.Enum("user", "admin"), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP, server_default=NOW),
        sa.Column("updated_at", sa.TIMESTAMP, server_default=NOW_ON_UPDATE),
        sa.Index("country_code", "country_code", "phone_number", unique=True),
        sa.Index("email", "email", unique=True),
        **OPTIONS,
    )
    op.create_table(
        "login_attempts",
        _id(),
        _parent("user_id", "user.id"),
        sa.Column("failed_attempts", sa.Integer, nullable=False),
        sa.Column("last_failed_at", sa.TIMESTAMP, nullable=True),
    )
    op.create_table(
        "revoked_token_jti",
        _id(),
        _parent("user_id", "user.id"),
        sa.Column("jti", sa.String(128), nullable=False),
        sa.Column("exp", sa.TIMESTAMP, nullable=False),
        _created(),
        sa.UniqueConstraint("jti", name="jti"),
        **OPTIONS,
    )
    op.create_table(
        "genre",
        _id(),
        sa.Column("name", sa.String(100), nullable=False),
        _created(),
        sa.UniqueConstraint("name", name="name"),
        **OPTIONS,
    )
    op.create_table(
        "movie",
        _id(),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text),
        sa.Column("year", sa.SmallInteger),
        sa.Column("duration_minutes", sa.SmallInteger),
        sa.Column("director", sa.String(255)),
        sa.Column("poster_url", sa.String(500)),
        _created(),
        _updated(),
        **OPTIONS,
    )
    op.create_table(
        "movie_genre",
        _parent("movie_id", "movie.id"),
        _parent("genre_id", "genre.id"),
        sa.PrimaryKeyConstraint("movie_id", "genre_id"),
        **OPTIONS,
    )
    op.create_table(
        "showtime",
        _id(),
        _parent("movie_id", "movie.id"),
        sa.Column("show_datetime", sa.DateTime, nullable=False),
        _created(),
        _updated(),
        **OPTIONS,
    )
    op.create_table(
        "seat",
        _id(),
        _parent("showtime_id", "showtime.id"),
        sa.Column("seat_number", sa.String(10), nullable=False),
        sa.Column("is_reserved", sa.Boolean, nullable=False),
        _created(),
        _updated(),
        **OPTIONS,
    )
    op.create_table(
        "reservation",
        _id(),
        _parent("user_id", "user.id"),
        _parent("showtime_id", "showtime.id"),
        _parent("seat_id", "seat.id"),
        sa.Column("reserved_at", sa.TIMESTAMP, server_default=NOW, nullable=False),
        sa.UniqueConstraint("seat_id", name="unique_seat_reservation"),
        **OPTIONS,
    )


def downgrade() -> None:
    for table in (
        "reservation",
        "seat",
        "showtime",
        "movie_genre",
        "movie",
        "genre",
        "revoked_token_jti",
        "login_attempts",
        "user",
    ):
        op.drop_table(table)

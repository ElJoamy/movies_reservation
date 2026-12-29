"""create sessions and photos

Sessions replace the list of revoked tokens, so everybody has to log in again. The
photos leave the table of users. The database also checks that a reserved seat has the
showtime of its reservation, that a cancelled reservation has its date, and amounts.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-29 17:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ASCII = "ascii_bin"
TIMESTAMP = mysql.DATETIME(fsp=6)
CHECKS = (
    ("movies", "ck_movies_duration", "duration_minutes > 0"),
    ("reservations", "ck_reservations_amount", "total_amount >= 0"),
    (
        "reservations",
        "ck_reservations_cancelled",
        "(status = 'cancelled') = (cancelled_at IS NOT NULL)",
    ),
    ("reservation_seats", "ck_reservation_seats_price", "price >= 0"),
)


def upgrade() -> None:
    _reject_invalid_rows()
    op.create_table(
        "user_sessions",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("public_id", sa.String(36, collation=ASCII), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("refresh_jti", sa.String(32, collation=ASCII), nullable=False),
        sa.Column("previous_refresh_jti", sa.String(32, collation=ASCII)),
        sa.Column("created_at", TIMESTAMP, nullable=False),
        sa.Column("last_refreshed_at", TIMESTAMP, nullable=False),
        sa.Column("expires_at", TIMESTAMP, nullable=False),
        sa.Column("revoked_at", TIMESTAMP),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
    )
    op.create_index(
        "ix_user_sessions_active",
        "user_sessions",
        ["user_id", "revoked_at", "expires_at"],
    )
    op.create_table(
        "user_photos",
        sa.Column("user_id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("content", mysql.LONGBLOB(), nullable=False),
        sa.Column("updated_at", TIMESTAMP, nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
    )
    op.execute(
        "INSERT INTO user_photos (user_id, content, updated_at) "
        "SELECT id, profile_photo, updated_at FROM users "
        "WHERE profile_photo IS NOT NULL"
    )
    op.execute("ALTER TABLE users DROP COLUMN has_photo, DROP COLUMN profile_photo")
    op.drop_table("user_revoked_tokens")

    for table, name, rule in CHECKS:
        op.create_check_constraint(name, table, rule)
    op.create_index(
        "uq_reservations_showtime", "reservations", ["id", "showtime_id"], unique=True
    )
    _replace_seat_keys(
        (["reservation_id", "showtime_id"], "reservations", ["id", "showtime_id"])
    )


def downgrade() -> None:
    _replace_seat_keys(
        (["reservation_id"], "reservations", ["id"]),
        (["showtime_id"], "showtimes", ["id"]),
    )
    op.drop_index("uq_reservations_showtime", "reservations")
    for table, name, _ in CHECKS:
        op.drop_constraint(name, table, type_="check")

    op.create_table(
        "user_revoked_tokens",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("jti", sa.String(64, collation=ASCII), nullable=False),
        sa.Column("created_at", TIMESTAMP, nullable=False),
        sa.Column("expires_at", TIMESTAMP, nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("jti"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
    )
    op.execute(
        "ALTER TABLE users ADD has_photo BOOL NOT NULL DEFAULT 0 AFTER country, "
        "ADD profile_photo LONGBLOB AFTER has_photo"
    )
    op.execute("ALTER TABLE users ALTER has_photo DROP DEFAULT")
    op.execute(
        "UPDATE users JOIN user_photos ON user_photos.user_id = users.id "
        "SET users.has_photo = 1, users.profile_photo = user_photos.content"
    )
    op.drop_table("user_photos")
    op.drop_table("user_sessions")


def _reject_invalid_rows() -> None:
    """Fail before any DDL, because MySQL cannot roll it back."""
    connection = op.get_bind()
    queries = {
        name: f"SELECT COUNT(*) FROM {table} WHERE NOT ({rule})"
        for table, name, rule in CHECKS
    } | {
        "seats with another showtime than their reservation": (
            "SELECT COUNT(*) FROM reservation_seats s "
            "JOIN reservations r ON r.id = s.reservation_id "
            "WHERE r.showtime_id <> s.showtime_id"
        )
    }
    problems = [
        f"{count} {label}"
        for label, query in queries.items()
        if (count := connection.scalar(sa.text(query)))
    ]
    if problems:
        raise RuntimeError("Fix this data before upgrading: " + ", ".join(problems))


def _replace_seat_keys(*keys: tuple[list[str], str, list[str]]) -> None:
    """The key to the seat itself never changes."""
    inspector = sa.inspect(op.get_bind())
    for key in inspector.get_foreign_keys("reservation_seats"):
        if key["constrained_columns"] != ["seat_id"]:
            op.drop_constraint(
                str(key["name"]), "reservation_seats", type_="foreignkey"
            )
    # The index that MySQL created for the old key; it creates the new one.
    op.drop_index("reservation_id", "reservation_seats")
    for columns, parent, targets in keys:
        ondelete = "CASCADE" if parent == "reservations" else None
        op.create_foreign_key(
            None, "reservation_seats", parent, columns, targets, ondelete=ondelete
        )

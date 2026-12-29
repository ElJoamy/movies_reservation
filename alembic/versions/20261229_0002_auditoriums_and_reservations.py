"""Auditoriums, priced showtimes and multi-seat reservations.

Existing rows are converted: every showtime moves to one auditorium with the
A1-E10 layout the old code generated, and each old reservation becomes a
confirmed reservation of one seat with price 0 (prices did not exist before).
Local showtimes are converted to UTC using CINEMA_TIMEZONE.

MySQL commits each DDL statement, so take a backup before upgrading real data.

Revision ID: 0002
Revises: 0001
"""

from datetime import UTC, timedelta
from typing import Any

import sqlalchemy as sa

from alembic import op
from src.config.settings import get_cinema_settings

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels = None
depends_on = None

OPTIONS: dict[str, Any] = {
    "mysql_charset": "utf8mb4",
    "mysql_collate": "utf8mb4_unicode_ci",
}
NOW = sa.text("CURRENT_TIMESTAMP")
DEFAULT_DURATION = 120
ROWS = "ABCDE"
SEATS_PER_ROW = 10
LEGACY_TIMESTAMPS = (
    ("user", "created_at", False),
    ("user", "updated_at", False),
    ("login_attempts", "last_failed_at", True),
    ("revoked_token_jti", "exp", False),
    ("revoked_token_jti", "created_at", False),
    ("genre", "created_at", False),
    ("movie", "created_at", False),
    ("movie", "updated_at", False),
    ("showtime", "created_at", False),
    ("showtime", "updated_at", False),
)
REQUIRED_USER_COLUMNS = {
    "name": 100,
    "lastname": 100,
    "nickname": 50,
    "email": 255,
    "password": 255,
    "country_code": 6,
    "phone_number": 20,
    "country": 100,
}


def _id() -> sa.Column[Any]:
    return sa.Column("id", sa.Integer, primary_key=True, autoincrement=True)


def _timestamps() -> list[sa.Column[Any]]:
    return [
        sa.Column(name, sa.DateTime, server_default=NOW, nullable=False)
        for name in ("created_at", "updated_at")
    ]


def _foreign_key(
    table: str, column: str, parent: str, ondelete: str
) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{parent}.id"], name=f"fk_{table}_{column}", ondelete=ondelete
    )


def upgrade() -> None:
    connection = op.get_bind()
    _reject_unconvertible_rows(connection)
    has_showtimes = bool(
        connection.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM showtime)"))
    )
    _normalize_columns(connection)
    _upgrade_users()
    _upgrade_movies(connection)
    # Foreign key names are unique per database, so the old ones go first.
    for table in ("reservation", "seat", "showtime"):
        _drop_foreign_keys(connection, table)
    _create_auditoriums()
    auditorium_id = _legacy_auditorium(connection) if has_showtimes else None
    _upgrade_showtimes(connection, auditorium_id)
    _create_reservations()
    if auditorium_id is not None:
        _copy_reservations(connection, auditorium_id)
    op.drop_table("legacy_reservation")
    op.drop_table("legacy_seat")


def downgrade() -> None:
    raise NotImplementedError(
        "0002 cannot be reverted without losing reservations; restore a backup"
    )


def _reject_unconvertible_rows(connection: sa.Connection) -> None:
    """Fail before any DDL, because MySQL cannot roll it back."""
    missing = " OR ".join(f"{column} IS NULL" for column in REQUIRED_USER_COLUMNS)
    checks = {
        "users with empty required fields": (
            f"SELECT COUNT(*) FROM user WHERE {missing}"
        ),
        "phone numbers used twice": (
            "SELECT COUNT(*) FROM (SELECT 1 FROM user "
            "GROUP BY country_code, phone_number HAVING COUNT(*) > 1) d"
        ),
        "reserved seats outside A1-E10": (
            "SELECT COUNT(*) FROM reservation r JOIN seat s ON s.id = r.seat_id "
            "WHERE s.seat_number NOT REGEXP '^[A-E]([1-9]|10)$'"
        ),
        "seats reserved twice": (
            "SELECT COUNT(*) FROM (SELECT 1 FROM reservation r "
            "JOIN seat s ON s.id = r.seat_id "
            "GROUP BY s.showtime_id, s.seat_number HAVING COUNT(*) > 1) d"
        ),
    }
    problems = [
        f"{count} {label}"
        for label, query in checks.items()
        if (count := connection.scalar(sa.text(query)))
    ]
    if problems:
        raise RuntimeError("Fix this data before upgrading: " + ", ".join(problems))


def _drop_foreign_keys(connection: sa.Connection, table: str) -> None:
    for key in sa.inspect(connection).get_foreign_keys(table):
        if key["name"]:
            op.drop_constraint(key["name"], table, type_="foreignkey")


def _normalize_columns(connection: sa.Connection) -> None:
    """Level the differences between the ORM and the removed db/init.sql."""
    # The migration session runs in UTC, so TIMESTAMP values keep their instant.
    for table, column, nullable in LEGACY_TIMESTAMPS:
        if not nullable:
            op.execute(
                f"UPDATE {table} SET {column} = CURRENT_TIMESTAMP "
                f"WHERE {column} IS NULL"
            )
        has_default = column in {"created_at", "updated_at"}
        op.alter_column(
            table,
            column,
            existing_type=sa.TIMESTAMP,
            type_=sa.DateTime,
            nullable=nullable,
            server_default=NOW if has_default else None,
        )
    for column, length in REQUIRED_USER_COLUMNS.items():
        op.alter_column("user", column, existing_type=sa.String(length), nullable=False)
    unique = {
        tuple(index["column_names"])
        for index in sa.inspect(connection).get_indexes("user")
        if index["unique"]
    }
    if ("country_code", "phone_number") not in unique:
        op.create_unique_constraint(
            "country_code", "user", ["country_code", "phone_number"]
        )


def _upgrade_users() -> None:
    op.add_column(
        "user",
        sa.Column("token_version", sa.Integer, server_default="0", nullable=False),
    )
    op.add_column(
        "user", sa.Column("has_photo", sa.Boolean, server_default="0", nullable=False)
    )
    op.execute("UPDATE user SET has_photo = 1 WHERE profile_photo IS NOT NULL")
    # Counters are short-lived; clearing them removes possible duplicates.
    op.execute("DELETE FROM login_attempts")
    op.alter_column(
        "login_attempts", "failed_attempts", existing_type=sa.Integer, nullable=False
    )
    op.create_unique_constraint(
        "uq_login_attempts_user_id", "login_attempts", ["user_id"]
    )


def _upgrade_movies(connection: sa.Connection) -> None:
    op.execute(
        f"UPDATE movie SET duration_minutes = {DEFAULT_DURATION} "
        "WHERE duration_minutes IS NULL OR duration_minutes < 1"
    )
    op.alter_column(
        "movie", "duration_minutes", existing_type=sa.SmallInteger, nullable=False
    )
    # Only databases created from the removed db/init.sql have this column.
    inspector = sa.inspect(connection)
    if "genre_id" in {column["name"] for column in inspector.get_columns("movie")}:
        op.execute(
            "INSERT IGNORE INTO movie_genre (movie_id, genre_id) "
            "SELECT id, genre_id FROM movie WHERE genre_id IS NOT NULL"
        )
        for key in inspector.get_foreign_keys("movie"):
            if key["constrained_columns"] == ["genre_id"] and key["name"]:
                op.drop_constraint(key["name"], "movie", type_="foreignkey")
        op.drop_column("movie", "genre_id")


def _create_auditoriums() -> None:
    op.create_table(
        "auditorium",
        _id(),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("row_count", sa.SmallInteger, nullable=False),
        sa.Column("seats_per_row", sa.SmallInteger, nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("name", name="uq_auditorium_name"),
        sa.CheckConstraint(
            "row_count BETWEEN 1 AND 26", name=op.f("ck_auditorium_row_count")
        ),
        sa.CheckConstraint(
            "seats_per_row BETWEEN 1 AND 50", name=op.f("ck_auditorium_seats_per_row")
        ),
        **OPTIONS,
    )
    op.rename_table("reservation", "legacy_reservation")
    op.rename_table("seat", "legacy_seat")
    op.create_table(
        "seat",
        _id(),
        sa.Column("auditorium_id", sa.Integer, nullable=False),
        sa.Column("row_label", sa.String(1), nullable=False),
        sa.Column("seat_number", sa.SmallInteger, nullable=False),
        _foreign_key("seat", "auditorium_id", "auditorium", "CASCADE"),
        sa.UniqueConstraint(
            "auditorium_id",
            "row_label",
            "seat_number",
            name="uq_seat_auditorium_id_row_label_seat_number",
        ),
        **OPTIONS,
    )


def _legacy_auditorium(connection: sa.Connection) -> int:
    auditorium_id = connection.execute(
        sa.text(
            "INSERT INTO auditorium (name, row_count, seats_per_row) "
            "VALUES ('Main auditorium', :rows, :seats)"
        ),
        {"rows": len(ROWS), "seats": SEATS_PER_ROW},
    ).lastrowid
    connection.execute(
        sa.text(
            "INSERT INTO seat (auditorium_id, row_label, seat_number) "
            "VALUES (:auditorium, :row, :number)"
        ),
        [
            {"auditorium": auditorium_id, "row": row, "number": number}
            for row in ROWS
            for number in range(1, SEATS_PER_ROW + 1)
        ],
    )
    return int(auditorium_id)


def _upgrade_showtimes(connection: sa.Connection, auditorium_id: int | None) -> None:
    op.alter_column(
        "showtime",
        "show_datetime",
        new_column_name="starts_at",
        existing_type=sa.DateTime,
        existing_nullable=False,
    )
    op.add_column("showtime", sa.Column("auditorium_id", sa.Integer))
    op.add_column("showtime", sa.Column("ends_at", sa.DateTime))
    op.add_column(
        "showtime",
        sa.Column("price", sa.Numeric(10, 2), server_default="0", nullable=False),
    )
    op.add_column(
        "showtime",
        sa.Column(
            "status",
            sa.Enum("scheduled", "cancelled"),
            server_default="scheduled",
            nullable=False,
        ),
    )
    zone = get_cinema_settings().zone
    rows = connection.execute(
        sa.text(
            "SELECT s.id, s.starts_at, m.duration_minutes "
            "FROM showtime s JOIN movie m ON m.id = s.movie_id"
        )
    ).all()
    for showtime_id, local_start, duration in rows:
        start = local_start.replace(tzinfo=zone).astimezone(UTC).replace(tzinfo=None)
        connection.execute(
            sa.text(
                "UPDATE showtime SET starts_at = :start, ends_at = :end, "
                "auditorium_id = :auditorium WHERE id = :id"
            ),
            {
                "start": start,
                "end": start + timedelta(minutes=duration),
                "auditorium": auditorium_id,
                "id": showtime_id,
            },
        )
    op.alter_column(
        "showtime", "auditorium_id", existing_type=sa.Integer, nullable=False
    )
    op.alter_column("showtime", "ends_at", existing_type=sa.DateTime, nullable=False)
    op.alter_column(
        "showtime",
        "price",
        existing_type=sa.Numeric(10, 2),
        existing_nullable=False,
        server_default=None,
    )
    op.create_index(
        "ix_showtime_auditorium_id_starts_at",
        "showtime",
        ["auditorium_id", "starts_at"],
    )
    op.create_index("ix_showtime_starts_at", "showtime", ["starts_at"])
    op.create_check_constraint(
        op.f("ck_showtime_period"), "showtime", "ends_at > starts_at"
    )
    op.create_check_constraint(op.f("ck_showtime_price"), "showtime", "price >= 0")
    for column, parent in (("movie_id", "movie"), ("auditorium_id", "auditorium")):
        op.create_foreign_key(
            f"fk_showtime_{column}",
            "showtime",
            parent,
            [column],
            ["id"],
            ondelete="RESTRICT",
        )


def _create_reservations() -> None:
    op.create_table(
        "reservation",
        _id(),
        sa.Column("user_id", sa.Integer, nullable=False),
        sa.Column("showtime_id", sa.Integer, nullable=False),
        sa.Column(
            "status",
            sa.Enum("confirmed", "cancelled"),
            server_default="confirmed",
            nullable=False,
        ),
        sa.Column("total_amount", sa.Numeric(10, 2), nullable=False),
        sa.Column("cancelled_at", sa.DateTime),
        *_timestamps(),
        _foreign_key("reservation", "user_id", "user", "RESTRICT"),
        _foreign_key("reservation", "showtime_id", "showtime", "RESTRICT"),
        sa.Index("ix_reservation_user_id_created_at", "user_id", "created_at"),
        sa.Index("ix_reservation_showtime_id_status", "showtime_id", "status"),
        **OPTIONS,
    )
    op.create_table(
        "reservation_seat",
        _id(),
        sa.Column("reservation_id", sa.Integer, nullable=False),
        sa.Column("showtime_id", sa.Integer, nullable=False),
        sa.Column("seat_id", sa.Integer, nullable=False),
        sa.Column("price", sa.Numeric(10, 2), nullable=False),
        sa.Column("active", sa.Boolean, nullable=True),
        _foreign_key("reservation_seat", "reservation_id", "reservation", "CASCADE"),
        _foreign_key("reservation_seat", "showtime_id", "showtime", "RESTRICT"),
        _foreign_key("reservation_seat", "seat_id", "seat", "RESTRICT"),
        sa.UniqueConstraint(
            "showtime_id", "seat_id", "active", name="uq_reservation_seat_holder"
        ),
        sa.CheckConstraint("active = 1", name=op.f("ck_reservation_seat_active")),
        **OPTIONS,
    )


def _copy_reservations(connection: sa.Connection, auditorium_id: int) -> None:
    connection.execute(
        sa.text(
            "INSERT INTO reservation "
            "(id, user_id, showtime_id, total_amount, created_at, updated_at) "
            "SELECT r.id, r.user_id, s.showtime_id, 0, r.reserved_at, r.reserved_at "
            "FROM legacy_reservation r JOIN legacy_seat s ON s.id = r.seat_id"
        )
    )
    connection.execute(
        sa.text(
            "INSERT INTO reservation_seat "
            "(reservation_id, showtime_id, seat_id, price, active) "
            "SELECT r.id, old.showtime_id, seat.id, 0, 1 "
            "FROM legacy_reservation r "
            "JOIN legacy_seat old ON old.id = r.seat_id "
            "JOIN seat ON seat.auditorium_id = :auditorium "
            "AND seat.row_label = LEFT(old.seat_number, 1) "
            "AND seat.seat_number = CAST(SUBSTRING(old.seat_number, 2) AS UNSIGNED)"
        ),
        {"auditorium": auditorium_id},
    )

"""align table conventions

Plural table names with the parts of a table under its name, public identifiers,
text states with a CHECK, microseconds, named indexes, and the columns in the order
of the models. Every row is kept.

MySQL commits each DDL statement, so take a backup before upgrading real data.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-29 12:00:00
"""

from collections.abc import Iterable, Sequence
from uuid import uuid4

import sqlalchemy as sa

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = {
    "user": "users",
    "revoked_token_jti": "user_revoked_tokens",
    "rate_limit_counter": "rate_limit_counters",
    "genre": "genres",
    "movie": "movies",
    "movie_genre": "movie_genres",
    "auditorium": "auditoriums",
    "seat": "auditorium_seats",
    "showtime": "showtimes",
    "reservation": "reservations",
    "reservation_seat": "reservation_seats",
}
# (table, column, parent, what happens when the parent is deleted)
FOREIGN_KEYS = (
    ("user_revoked_tokens", "user_id", "users", "CASCADE"),
    ("movie_genres", "movie_id", "movies", "CASCADE"),
    ("movie_genres", "genre_id", "genres", None),
    ("auditorium_seats", "auditorium_id", "auditoriums", "CASCADE"),
    ("showtimes", "movie_id", "movies", None),
    ("showtimes", "auditorium_id", "auditoriums", None),
    ("reservations", "user_id", "users", "CASCADE"),
    ("reservations", "showtime_id", "showtimes", None),
    ("reservation_seats", "reservation_id", "reservations", "CASCADE"),
    ("reservation_seats", "showtime_id", "showtimes", None),
    ("reservation_seats", "seat_id", "auditorium_seats", None),
)
OLD_FOREIGN_KEYS = (
    ("revoked_token_jti", "user_id", "user", "CASCADE"),
    ("movie_genre", "movie_id", "movie", "CASCADE"),
    ("movie_genre", "genre_id", "genre", "CASCADE"),
    ("seat", "auditorium_id", "auditorium", "CASCADE"),
    ("showtime", "movie_id", "movie", "RESTRICT"),
    ("showtime", "auditorium_id", "auditorium", "RESTRICT"),
    ("reservation", "user_id", "user", "RESTRICT"),
    ("reservation", "showtime_id", "showtime", "RESTRICT"),
    ("reservation_seat", "reservation_id", "reservation", "CASCADE"),
    ("reservation_seat", "showtime_id", "showtime", "RESTRICT"),
    ("reservation_seat", "seat_id", "seat", "RESTRICT"),
)
UTF8 = "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
ASCII = "CHARACTER SET ascii COLLATE ascii_bin"
CREATED = "MODIFY created_at DATETIME(6) NOT NULL"
UPDATED = "MODIFY updated_at DATETIME(6) NOT NULL"
OLD_NOW = "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP"
OLD_CREATED = f"MODIFY created_at {OLD_NOW}"
OLD_UPDATED = f"MODIFY updated_at {OLD_NOW}"


def upgrade() -> None:
    _reject_unconvertible_rows()
    _drop_foreign_keys(TABLES)
    for old, new in TABLES.items():
        op.rename_table(old, new)

    op.execute("UPDATE users SET email = LOWER(email)")
    _alter(
        "users",
        "MODIFY id BIGINT NOT NULL AUTO_INCREMENT",
        f"ADD public_id VARCHAR(36) {ASCII} AFTER id",
        "MODIFY email VARCHAR(254) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin "
        "NOT NULL AFTER public_id",
        f"CHANGE password password_hash VARCHAR(255) {UTF8} NOT NULL AFTER email",
        "CHANGE token_version credentials_version INT NOT NULL AFTER password_hash",
        f"CHANGE user_role role VARCHAR(20) {UTF8} NOT NULL AFTER credentials_version",
        f"MODIFY name VARCHAR(100) {UTF8} NOT NULL AFTER role",
        "MODIFY has_photo BOOL NOT NULL AFTER country",
        "MODIFY profile_photo LONGBLOB AFTER has_photo",
        f"{CREATED} AFTER profile_photo",
        f"{UPDATED} AFTER created_at",
        "RENAME INDEX country_code TO uq_users_phone",
        "ADD CONSTRAINT ck_role CHECK (role IN ('user', 'admin'))",
    )
    _alter(
        "user_revoked_tokens",
        "MODIFY id BIGINT NOT NULL AUTO_INCREMENT",
        "MODIFY user_id BIGINT NOT NULL",
        f"MODIFY jti VARCHAR(64) {ASCII} NOT NULL",
        f"{CREATED} AFTER jti",
        "CHANGE exp expires_at DATETIME(6) NOT NULL AFTER created_at",
    )
    _alter(
        "rate_limit_counters",
        f"MODIFY bucket_key VARCHAR(64) {ASCII} NOT NULL",
        "MODIFY window_started_at DATETIME(6) NOT NULL",
        "RENAME INDEX ix_rate_limit_counter_window_started_at "
        "TO ix_rate_limit_counters_window_started_at",
    )
    _alter("genres", CREATED)
    _alter(
        "movies",
        f"MODIFY poster_url VARCHAR(500) {UTF8} AFTER description",
        "MODIFY duration_minutes SMALLINT NOT NULL AFTER poster_url",
        CREATED,
        UPDATED,
    )
    _alter(
        "auditoriums",
        CREATED,
        UPDATED,
        "RENAME INDEX uq_auditorium_name TO name",
        "DROP CHECK ck_auditorium_row_count",
        "DROP CHECK ck_auditorium_seats_per_row",
        "ADD CONSTRAINT ck_auditoriums_row_count CHECK (row_count BETWEEN 1 AND 26)",
        "ADD CONSTRAINT ck_auditoriums_seats_per_row "
        "CHECK (seats_per_row BETWEEN 1 AND 50)",
    )
    _alter(
        "auditorium_seats",
        "RENAME INDEX uq_seat_auditorium_id_row_label_seat_number "
        "TO uq_auditorium_seats_position",
    )
    _alter(
        "showtimes",
        "MODIFY auditorium_id INT NOT NULL AFTER movie_id",
        "MODIFY starts_at DATETIME(6) NOT NULL AFTER auditorium_id",
        "MODIFY ends_at DATETIME(6) NOT NULL AFTER starts_at",
        "MODIFY price DECIMAL(10, 2) NOT NULL AFTER ends_at",
        f"MODIFY status VARCHAR(20) {UTF8} NOT NULL AFTER price",
        f"{CREATED} AFTER status",
        f"{UPDATED} AFTER created_at",
        "RENAME INDEX ix_showtime_auditorium_id_starts_at TO ix_showtimes_auditorium",
        "RENAME INDEX ix_showtime_starts_at TO ix_showtimes_starts_at",
        "DROP CHECK ck_showtime_period",
        "DROP CHECK ck_showtime_price",
        "ADD CONSTRAINT ck_showtimes_period CHECK (ends_at > starts_at)",
        "ADD CONSTRAINT ck_showtimes_price CHECK (price >= 0)",
        "ADD CONSTRAINT ck_showtimestatus CHECK (status IN ('scheduled', 'cancelled'))",
    )
    _alter(
        "reservations",
        "MODIFY id BIGINT NOT NULL AUTO_INCREMENT",
        f"ADD public_id VARCHAR(36) {ASCII} AFTER id",
        "MODIFY user_id BIGINT NOT NULL",
        f"MODIFY status VARCHAR(20) {UTF8} NOT NULL",
        f"{CREATED} AFTER total_amount",
        f"{UPDATED} AFTER created_at",
        "MODIFY cancelled_at DATETIME(6) AFTER updated_at",
        "RENAME INDEX ix_reservation_user_id_created_at TO ix_reservations_user",
        "RENAME INDEX ix_reservation_showtime_id_status TO ix_reservations_showtime",
        "ADD CONSTRAINT ck_reservationstatus "
        "CHECK (status IN ('confirmed', 'cancelled'))",
    )
    _alter(
        "reservation_seats",
        "MODIFY id BIGINT NOT NULL AUTO_INCREMENT",
        "MODIFY reservation_id BIGINT NOT NULL",
        "DROP CHECK ck_reservation_seat_active",
        "CHANGE active is_active BOOL",
        "RENAME INDEX uq_reservation_seat_holder TO uq_reservation_seats_holder",
        "ADD CONSTRAINT ck_reservation_seats_active CHECK (is_active = 1)",
    )
    for table in ("users", "reservations"):
        _fill_public_ids(table)
    for table, column, parent, ondelete in FOREIGN_KEYS:
        op.create_foreign_key(None, table, parent, [column], ["id"], ondelete=ondelete)


def downgrade() -> None:
    # Fails without changes if two emails differ only in their accents.
    _drop_foreign_keys(TABLES.values())
    _alter(
        "users",
        f"MODIFY email VARCHAR(255) {UTF8} NOT NULL",
    )
    _alter(
        "users",
        "MODIFY id INT NOT NULL AUTO_INCREMENT",
        "DROP CHECK ck_role",
        "DROP COLUMN public_id",
        f"MODIFY email VARCHAR(255) {UTF8} NOT NULL AFTER nickname",
        f"CHANGE password_hash password VARCHAR(255) {UTF8} NOT NULL AFTER email",
        "MODIFY profile_photo LONGBLOB AFTER country",
        f"CHANGE role user_role ENUM('user', 'admin') {UTF8} NOT NULL "
        "AFTER profile_photo",
        f"{OLD_CREATED} AFTER user_role",
        f"{OLD_UPDATED} AFTER created_at",
        "CHANGE credentials_version token_version INT NOT NULL DEFAULT 0 "
        "AFTER updated_at",
        "MODIFY has_photo BOOL NOT NULL DEFAULT 0 AFTER token_version",
        "RENAME INDEX uq_users_phone TO country_code",
    )
    _alter(
        "user_revoked_tokens",
        "MODIFY id INT NOT NULL AUTO_INCREMENT",
        "MODIFY user_id INT NOT NULL",
        f"MODIFY jti VARCHAR(128) {UTF8} NOT NULL",
        "CHANGE expires_at exp DATETIME NOT NULL AFTER jti",
        OLD_CREATED,
    )
    _alter(
        "rate_limit_counters",
        f"MODIFY bucket_key VARCHAR(64) {UTF8} NOT NULL",
        "MODIFY window_started_at DATETIME NOT NULL",
        "RENAME INDEX ix_rate_limit_counters_window_started_at "
        "TO ix_rate_limit_counter_window_started_at",
    )
    _alter("genres", OLD_CREATED)
    _alter(
        "movies",
        "MODIFY duration_minutes SMALLINT NOT NULL AFTER year",
        f"MODIFY poster_url VARCHAR(500) {UTF8} AFTER director",
        OLD_CREATED,
        OLD_UPDATED,
    )
    _alter(
        "auditoriums",
        OLD_CREATED,
        OLD_UPDATED,
        "RENAME INDEX name TO uq_auditorium_name",
        "DROP CHECK ck_auditoriums_row_count",
        "DROP CHECK ck_auditoriums_seats_per_row",
        "ADD CONSTRAINT ck_auditorium_row_count CHECK (row_count BETWEEN 1 AND 26)",
        "ADD CONSTRAINT ck_auditorium_seats_per_row "
        "CHECK (seats_per_row BETWEEN 1 AND 50)",
    )
    _alter(
        "auditorium_seats",
        "RENAME INDEX uq_auditorium_seats_position "
        "TO uq_seat_auditorium_id_row_label_seat_number",
    )
    _alter(
        "showtimes",
        "DROP CHECK ck_showtimes_period",
        "DROP CHECK ck_showtimes_price",
        "DROP CHECK ck_showtimestatus",
        "MODIFY starts_at DATETIME NOT NULL AFTER movie_id",
        f"{OLD_CREATED} AFTER starts_at",
        f"{OLD_UPDATED} AFTER created_at",
        "MODIFY auditorium_id INT NOT NULL AFTER updated_at",
        "MODIFY ends_at DATETIME NOT NULL AFTER auditorium_id",
        "MODIFY price DECIMAL(10, 2) NOT NULL AFTER ends_at",
        f"MODIFY status ENUM('scheduled', 'cancelled') {UTF8} NOT NULL "
        "DEFAULT 'scheduled' AFTER price",
        "RENAME INDEX ix_showtimes_auditorium TO ix_showtime_auditorium_id_starts_at",
        "RENAME INDEX ix_showtimes_starts_at TO ix_showtime_starts_at",
        "ADD CONSTRAINT ck_showtime_period CHECK (ends_at > starts_at)",
        "ADD CONSTRAINT ck_showtime_price CHECK (price >= 0)",
    )
    _alter(
        "reservations",
        "DROP CHECK ck_reservationstatus",
        "MODIFY id INT NOT NULL AUTO_INCREMENT",
        "DROP COLUMN public_id",
        "MODIFY user_id INT NOT NULL",
        f"MODIFY status ENUM('confirmed', 'cancelled') {UTF8} NOT NULL "
        "DEFAULT 'confirmed'",
        "MODIFY cancelled_at DATETIME AFTER total_amount",
        OLD_CREATED,
        OLD_UPDATED,
        "RENAME INDEX ix_reservations_user TO ix_reservation_user_id_created_at",
        "RENAME INDEX ix_reservations_showtime TO ix_reservation_showtime_id_status",
    )
    _alter(
        "reservation_seats",
        "DROP CHECK ck_reservation_seats_active",
        "MODIFY id INT NOT NULL AUTO_INCREMENT",
        "MODIFY reservation_id INT NOT NULL",
        "CHANGE is_active active BOOL",
        "RENAME INDEX uq_reservation_seats_holder TO uq_reservation_seat_holder",
        "ADD CONSTRAINT ck_reservation_seat_active CHECK (active = 1)",
    )
    for old, new in TABLES.items():
        op.rename_table(new, old)
    for table, column, parent, ondelete in OLD_FOREIGN_KEYS:
        op.create_foreign_key(
            f"fk_{table}_{column}", table, parent, [column], ["id"], ondelete=ondelete
        )


def _alter(table: str, *changes: str) -> None:
    """One statement per table, so each one changes completely or not at all."""
    op.execute(f"ALTER TABLE {table} {', '.join(changes)}")


def _reject_unconvertible_rows() -> None:
    """Fail before any DDL, because MySQL cannot roll it back."""
    checks = {
        "emails with more than 254 characters": (
            "SELECT COUNT(*) FROM user WHERE CHAR_LENGTH(email) > 254"
        ),
        "token identifiers that are not ASCII or have more than 64 characters": (
            "SELECT COUNT(*) FROM revoked_token_jti "
            "WHERE LENGTH(jti) > 64 OR LENGTH(jti) <> CHAR_LENGTH(jti)"
        ),
    }
    problems = [
        f"{count} {label}"
        for label, query in checks.items()
        if (count := op.get_bind().scalar(sa.text(query)))
    ]
    if problems:
        raise RuntimeError("Fix this data before upgrading: " + ", ".join(problems))


def _drop_foreign_keys(tables: Iterable[str]) -> None:
    """Also drop the indexes that MySQL created for them; it creates them again."""
    inspector = sa.inspect(op.get_bind())
    for table in tables:
        keys = inspector.get_foreign_keys(table)
        columns = [key["constrained_columns"] for key in keys]
        indexes = [
            index["name"]
            for index in inspector.get_indexes(table)
            if not index["unique"] and index["column_names"] in columns
        ]
        drops = [f"DROP FOREIGN KEY `{key['name']}`" for key in keys]
        drops += [f"DROP INDEX `{name}`" for name in indexes]
        if drops:
            _alter(f"`{table}`", *drops)


def _fill_public_ids(table: str) -> None:
    connection = op.get_bind()
    ids = connection.scalars(sa.text(f"SELECT id FROM {table}")).all()
    if ids:
        connection.execute(
            sa.text(f"UPDATE {table} SET public_id = :public WHERE id = :id"),
            [{"public": str(uuid4()), "id": row_id} for row_id in ids],
        )
    _alter(
        table,
        f"MODIFY public_id VARCHAR(36) {ASCII} NOT NULL",
        "ADD UNIQUE INDEX public_id (public_id)",
    )

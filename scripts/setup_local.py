"""Prepare a local checkout: `.env` with generated secrets, and the database.

Safe to repeat: an existing `.env` or database is never changed.
"""

import getpass
import os
import secrets
import string
import sys
from pathlib import Path

import pymysql

ROOT = Path(__file__).resolve().parents[1]

ADMIN_EMAIL = "admin@example.com"


def _quote(value: str) -> str:
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def create_env_file(folder: Path) -> bool:
    """Return whether the file was created."""
    target = folder / ".env"
    if target.exists():
        return False
    password = os.environ.get("DB_PASSWORD")
    if password is None:
        password = getpass.getpass("Password of the MySQL user root: ")
    letters = "".join(secrets.choice(string.ascii_letters) for _ in range(16))
    values = {
        "DB_PASSWORD": password,
        "JWT_SECRET": secrets.token_urlsafe(48),
        "SEED_ADMIN_EMAIL": ADMIN_EMAIL,
        # The prefix satisfies the password rules whatever letters follow.
        "SEED_ADMIN_PASSWORD": f"Aa7-{letters}",
    }
    lines = (folder / ".env.example").read_text(encoding="utf-8").splitlines()
    for number, line in enumerate(lines):
        name = line.partition("=")[0]
        if name in values:
            lines[number] = f"{name}={_quote(values[name])}"
    # Only the owner can read it, from the moment it exists.
    with open(os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as env:
        env.write("\n".join(lines) + "\n")
    return True


def create_database() -> None:
    from src.config.database import connect_args
    from src.config.settings import get_database_settings

    settings = get_database_settings()
    connection = pymysql.connect(
        host=settings.host,
        port=settings.port,
        user=settings.user,
        password=settings.password.get_secret_value(),
        **connect_args(),
    )
    with connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT 1 FROM information_schema.schemata WHERE schema_name = %s",
            (settings.name,),
        )
        if cursor.fetchone():
            print(f"Database {settings.name} already exists: kept")
            return
        # DatabaseSettings only accepts letters, digits and underscores.
        cursor.execute(
            f"CREATE DATABASE `{settings.name}` "
            "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        )
    print(f"Database {settings.name} created")


def main() -> None:
    if create_env_file(ROOT):
        print(f".env created. First admin: {ADMIN_EMAIL}, with SEED_ADMIN_PASSWORD")
    else:
        print(".env already exists: kept")
    create_database()
    print("Next: uv run alembic upgrade head")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    main()

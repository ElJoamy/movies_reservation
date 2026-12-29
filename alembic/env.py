"""Alembic environment. Uses the sync PyMySQL driver with the app settings."""

from logging.config import fileConfig

from sqlalchemy import Enum, create_engine
from sqlalchemy.pool import NullPool

from alembic import context
from src.config.database import connect_args
from src.config.settings import get_database_settings
from src.models.base import Base

_CONFIG_FILE = context.config.config_file_name
# The tests migrate in their own process and keep the application handlers.
if _CONFIG_FILE and context.config.attributes.get("configure_logging", True):
    fileConfig(_CONFIG_FILE, disable_existing_loggers=False)


# Alembic does not see the CHECK that each Enum column creates in the metadata, so
# it would propose dropping it from the database.
_ENUM_CHECKS = {
    column.type.name
    for table in Base.metadata.tables.values()
    for column in table.columns
    if isinstance(column.type, Enum)
}


def include_object(
    _object: object, name: str | None, type_: str, reflected: bool, _compare_to: object
) -> bool:
    return not (type_ == "check_constraint" and reflected and name in _ENUM_CHECKS)


def run_migrations_online() -> None:
    engine = create_engine(
        get_database_settings().url.set(drivername="mysql+pymysql"),
        connect_args=connect_args(),
        poolclass=NullPool,
        # Errors would quote the converted rows.
        hide_parameters=True,
    )
    with engine.begin() as connection:
        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            include_object=include_object,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    # 0002 converts rows in Python, so it cannot be rendered as a SQL script.
    raise SystemExit("Offline mode is not supported; run against a database")
run_migrations_online()

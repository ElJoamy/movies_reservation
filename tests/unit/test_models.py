"""The conventions of the tables, so that a new one follows them."""

import re

import pytest
from sqlalchemy import DateTime, Enum, Table

from src.models.base import Base, Timestamp

TABLES = list(Base.metadata.tables.values())
# Deleting the row of the left deletes its parts, and nothing else.
CASCADES = {
    "users": {"user_sessions", "reservations"},
    "cinema_movies": {"cinema_movie_genres"},
    "cinema_auditoriums": {"cinema_auditorium_seats"},
    "reservations": {"reservation_seats"},
}


@pytest.mark.parametrize("table", TABLES, ids=lambda table: table.name)
def test_table_conventions(table: Table) -> None:
    assert re.fullmatch(r"[a-z]+(_[a-z]+)*s", table.name)
    for index in table.indexes:
        prefix = "uq" if index.unique else "ix"
        assert str(index.name).startswith(f"{prefix}_{table.name}_")
    for column in table.columns:
        assert column.server_default is None
        assert not isinstance(column.type, DateTime)
        if isinstance(column.type, Timestamp):
            assert column.name.endswith("_at")
        if isinstance(column.type, Enum):
            assert not column.type.native_enum


def test_the_model_file_says_the_area_of_the_table() -> None:
    for mapper in Base.registry.mappers:
        area = mapper.class_.__module__.rpartition(".")[2].removesuffix("_models")
        assert str(mapper.local_table).startswith((area, "rate_limit")), mapper


def test_only_parts_are_deleted_with_their_owner() -> None:
    cascades: dict[str, set[str]] = {}
    for table in TABLES:
        for key in table.foreign_keys:
            if key.ondelete:
                assert key.ondelete == "CASCADE"
                cascades.setdefault(key.column.table.name, set()).add(table.name)

    assert cascades == CASCADES

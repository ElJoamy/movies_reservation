"""Declarative base and the column types shared by every table."""

from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4

from sqlalchemy import Dialect, Enum
from sqlalchemy.dialects.mysql import DATETIME
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.types import TypeDecorator


class Base(DeclarativeBase):
    pass


ASCII = "ascii_bin"


class Timestamp(TypeDecorator[datetime]):
    """Stores UTC in a naive MySQL column and always returns aware values."""

    impl = DATETIME(fsp=6)
    cache_ok = True

    def process_bind_param(
        self, value: datetime | None, dialect: Dialect
    ) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Naive datetimes are not accepted")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(
        self, value: datetime | None, dialect: Dialect
    ) -> datetime | None:
        return None if value is None else value.replace(tzinfo=UTC)


def enum_column[EnumT: StrEnum](enum_type: type[EnumT]) -> Enum:
    """Text with a CHECK: a new value does not rebuild the table."""
    return Enum(
        enum_type,
        native_enum=False,
        length=20,
        create_constraint=True,
        name=f"ck_{enum_type.__name__.lower()}",
        values_callable=lambda members: [member.value for member in members],
    )


def new_public_id() -> str:
    return str(uuid4())

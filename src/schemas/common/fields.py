"""Reusable validated field types."""

import re
from datetime import date
from decimal import Decimal
from typing import Annotated, ClassVar, Self

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    Field,
    HttpUrl,
    PlainSerializer,
    StringConstraints,
    TypeAdapter,
    WithJsonSchema,
    field_validator,
    model_validator,
)

from src.config.settings import get_cinema_settings
from src.utils.validators import (
    check_email_domain,
    check_password_strength,
    check_visible_text,
)

MIN_YEAR, MAX_YEAR = 1900, 2100


def text(max_length: int) -> StringConstraints:
    return StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)


def _check_url(value: str) -> str:
    return str(TypeAdapter(HttpUrl).validate_python(value))


def _check_year[DateT: date](value: DateT) -> DateT:
    """Near the limits of the calendar, converting timezones overflows."""
    if not MIN_YEAR <= value.year <= MAX_YEAR:
        raise ValueError(f"The year must be between {MIN_YEAR} and {MAX_YEAR}")
    return value


def _check_iso(value: object) -> object:
    """Pydantic also reads numbers as seconds since 1970; dates are only ISO 8601."""
    if isinstance(value, date) or (
        isinstance(value, str) and re.match(r"\d{4}-\d{2}-\d{2}", value)
    ):
        return value
    raise ValueError("Use the ISO 8601 format, such as 2030-05-20")


_VISIBLE = AfterValidator(check_visible_text)

Name = Annotated[str, text(100), _VISIBLE]
FullName = Annotated[str, text(120), _VISIBLE]
Title = Annotated[str, text(255), _VISIBLE]
LongText = Annotated[
    str,
    text(5000),
    AfterValidator(lambda value: check_visible_text(value, allowed="\n\r\t")),
]
Email = Annotated[EmailStr, Field(max_length=254), AfterValidator(check_email_domain)]
Password = Annotated[
    str,
    StringConstraints(min_length=8, max_length=128),
    AfterValidator(check_password_strength),
]
Url = Annotated[
    str,
    StringConstraints(max_length=500),
    AfterValidator(_check_url),
    AfterValidator(lambda value: _limit(value, 500)),
    WithJsonSchema({"type": "string", "format": "uri", "maxLength": 500}),
]
Price = Annotated[Decimal, Field(ge=0, le=Decimal("99999.99"), decimal_places=2)]
Id = Annotated[int, Field(ge=1, le=2_147_483_647)]
# Seconds are the precision stored in the database.
Instant = Annotated[
    AwareDatetime,
    BeforeValidator(_check_iso),
    AfterValidator(_check_year),
    AfterValidator(lambda value: value.replace(microsecond=0)),
]
Day = Annotated[date, BeforeValidator(_check_iso), AfterValidator(_check_year)]
Money = Annotated[
    Decimal,
    PlainSerializer(lambda value: f"{value:.2f}", return_type=str, when_used="json"),
]


def _limit(value: str, maximum: int) -> str:
    if len(value) > maximum:
        raise ValueError(f"URL must have at most {maximum} characters")
    return value


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def reject_booleans(cls, value: object) -> object:
        """In Python `True` is also 1, so it would be read as the first identifier."""
        if any(
            isinstance(item, bool)
            for item in (value if isinstance(value, list) else [value])
        ):
            raise ValueError("Booleans are not allowed")
        return value


class PatchModel(RequestModel):
    """Partial update: omitted fields keep their value."""

    nullable: ClassVar[frozenset[str]] = frozenset()

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Send at least one field")
        for name in self.model_fields_set - self.nullable:
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self

    def changes(self) -> dict[str, object]:
        return self.model_dump(exclude_unset=True)


class OrmModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


CURRENCY = get_cinema_settings().currency

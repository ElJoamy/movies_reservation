"""Tables of the cinema: its movies, its rooms with their seats, and the schedule."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.models.base import Base, Timestamp, enum_column
from src.utils.clock import utc_now


class ShowtimeStatus(StrEnum):
    SCHEDULED = "scheduled"
    CANCELLED = "cancelled"


class Genre(Base):
    """A genre in use cannot be deleted."""

    __tablename__ = "cinema_genres"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    created_at: Mapped[datetime] = mapped_column(Timestamp, default=utc_now)


class Movie(Base):
    """A movie with showtimes cannot be deleted."""

    __tablename__ = "cinema_movies"
    __table_args__ = (
        CheckConstraint("duration_minutes > 0", name="ck_cinema_movies_duration"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    # The API requires these two; NULL only in movies of the first version.
    description: Mapped[str | None] = mapped_column(Text)
    poster_url: Mapped[str | None] = mapped_column(String(500))
    duration_minutes: Mapped[int] = mapped_column(SmallInteger)
    year: Mapped[int | None] = mapped_column(SmallInteger)
    director: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(Timestamp, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        Timestamp, default=utc_now, onupdate=utc_now
    )
    genres: Mapped[list[Genre]] = relationship(
        secondary="cinema_movie_genres", order_by=Genre.name, lazy="raise"
    )


class MovieGenre(Base):
    """A genre of a movie. A genre in use cannot be deleted."""

    __tablename__ = "cinema_movie_genres"

    movie_id: Mapped[int] = mapped_column(
        ForeignKey("cinema_movies.id", ondelete="CASCADE"), primary_key=True
    )
    genre_id: Mapped[int] = mapped_column(
        ForeignKey("cinema_genres.id"), primary_key=True
    )


class Auditorium(Base):
    """A room. Its size is fixed, because its seats are created with it."""

    __tablename__ = "cinema_auditoriums"
    __table_args__ = (
        CheckConstraint(
            "row_count BETWEEN 1 AND 26", name="ck_cinema_auditoriums_row_count"
        ),
        CheckConstraint(
            "seats_per_row BETWEEN 1 AND 50", name="ck_cinema_auditoriums_seats_per_row"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    row_count: Mapped[int] = mapped_column(SmallInteger)
    seats_per_row: Mapped[int] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = mapped_column(Timestamp, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        Timestamp, default=utc_now, onupdate=utc_now
    )

    @property
    def capacity(self) -> int:
        return self.row_count * self.seats_per_row


class Seat(Base):
    """A physical seat; its availability belongs to each showtime."""

    __tablename__ = "cinema_auditorium_seats"
    __table_args__ = (
        Index(
            "uq_cinema_auditorium_seats_position",
            "auditorium_id",
            "row_label",
            "seat_number",
            unique=True,
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    auditorium_id: Mapped[int] = mapped_column(
        ForeignKey("cinema_auditoriums.id", ondelete="CASCADE")
    )
    row_label: Mapped[str] = mapped_column(String(1))
    seat_number: Mapped[int] = mapped_column(SmallInteger)

    @property
    def label(self) -> str:
        return f"{self.row_label}{self.seat_number}"


class Showtime(Base):
    """A movie in a room. With reservations it is cancelled, never deleted."""

    __tablename__ = "cinema_showtimes"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="ck_cinema_showtimes_period"),
        CheckConstraint("price >= 0", name="ck_cinema_showtimes_price"),
        Index("ix_cinema_showtimes_auditorium", "auditorium_id", "starts_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    movie_id: Mapped[int] = mapped_column(ForeignKey("cinema_movies.id"))
    auditorium_id: Mapped[int] = mapped_column(ForeignKey("cinema_auditoriums.id"))
    starts_at: Mapped[datetime] = mapped_column(Timestamp, index=True)
    ends_at: Mapped[datetime] = mapped_column(Timestamp)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    status: Mapped[ShowtimeStatus] = mapped_column(
        enum_column(ShowtimeStatus), default=ShowtimeStatus.SCHEDULED
    )
    created_at: Mapped[datetime] = mapped_column(Timestamp, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        Timestamp, default=utc_now, onupdate=utc_now
    )
    movie: Mapped[Movie] = relationship(lazy="raise")
    auditorium: Mapped[Auditorium] = relationship(lazy="raise")

    @property
    def is_bookable(self) -> bool:
        """Scheduled and not started: the state that allows any change."""
        return self.status is ShowtimeStatus.SCHEDULED and self.starts_at > utc_now()

"""What users reserve."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.models.base import ASCII, Base, Timestamp, enum_column, new_public_id
from src.models.cinema_models import Seat, Showtime
from src.models.user_models import User
from src.utils.clock import utc_now


class ReservationStatus(StrEnum):
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"


class Reservation(Base):
    """What a user bought for one showtime. Cancelling it keeps the row."""

    __tablename__ = "reservations"
    __table_args__ = (
        CheckConstraint("total_amount >= 0", name="ck_reservations_amount"),
        CheckConstraint(
            "(status = 'cancelled') = (cancelled_at IS NOT NULL)",
            name="ck_reservations_cancelled",
        ),
        # Lets the seats refer to a reservation together with its showtime.
        Index("uq_reservations_showtime", "id", "showtime_id", unique=True),
        Index("ix_reservations_user", "user_id", "created_at"),
        Index("ix_reservations_showtime", "showtime_id", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    public_id: Mapped[str] = mapped_column(
        String(36, collation=ASCII), unique=True, default=new_public_id
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    showtime_id: Mapped[int] = mapped_column(ForeignKey("cinema_showtimes.id"))
    status: Mapped[ReservationStatus] = mapped_column(
        enum_column(ReservationStatus), default=ReservationStatus.CONFIRMED
    )
    total_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    created_at: Mapped[datetime] = mapped_column(Timestamp, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        Timestamp, default=utc_now, onupdate=utc_now
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(Timestamp)
    user: Mapped[User] = relationship(lazy="raise")
    showtime: Mapped[Showtime] = relationship(lazy="raise")
    seats: Mapped[list["ReservationSeat"]] = relationship(
        cascade="all, delete-orphan",
        lazy="raise",
        order_by="ReservationSeat.seat_id",
        passive_deletes=True,
    )


class ReservationSeat(Base):
    """One seat of a reservation, with the price that was paid.

    `is_active` is true while the seat is held and NULL once it is released. MySQL
    allows repeated NULLs in a unique key, so the index permits one holder per
    showtime seat and still keeps the history of cancelled ones. The showtime is
    here for that index, and the foreign key keeps it equal to the reservation's.
    """

    __tablename__ = "reservation_seats"
    __table_args__ = (
        ForeignKeyConstraint(
            ["reservation_id", "showtime_id"],
            ["reservations.id", "reservations.showtime_id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("is_active = 1", name="ck_reservation_seats_active"),
        CheckConstraint("price >= 0", name="ck_reservation_seats_price"),
        Index(
            "uq_reservation_seats_holder",
            "showtime_id",
            "seat_id",
            "is_active",
            unique=True,
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    reservation_id: Mapped[int] = mapped_column(BigInteger)
    showtime_id: Mapped[int]
    seat_id: Mapped[int] = mapped_column(ForeignKey("cinema_auditorium_seats.id"))
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    is_active: Mapped[bool | None] = mapped_column(default=True)
    seat: Mapped[Seat] = relationship(lazy="raise")

from datetime import date, datetime

from pydantic import BaseModel, Field

from src.models.cinema_models import ShowtimeStatus
from src.schemas.common.fields import CURRENCY, Money


class Occupancy(BaseModel):
    capacity: int = Field(description="Seats offered", examples=[96])
    reserved_seats: int = Field(description="Seats in confirmed reservations")
    occupancy_rate: float = Field(
        description="Reserved seats over capacity, from 0 to 1", examples=[0.25]
    )
    revenue: Money = Field(
        description=f"Confirmed reservations in {CURRENCY}", examples=["1080.00"]
    )


class ShowtimeReportRow(Occupancy):
    showtime_id: int = Field(description="Showtime identifier", examples=[21])
    movie_id: int = Field(description="Movie identifier", examples=[3])
    movie_title: str = Field(description="Movie title", examples=["Arrival"])
    auditorium_name: str = Field(description="Auditorium name", examples=["Room 1"])
    starts_at: datetime = Field(description="Start instant in UTC")
    status: ShowtimeStatus = Field(description="Scheduled or cancelled")


class MovieRevenue(Occupancy):
    movie_id: int = Field(description="Movie identifier", examples=[3])
    movie_title: str = Field(description="Movie title", examples=["Arrival"])
    showtimes: int = Field(description="Scheduled showtimes", examples=[12])


class RevenueReport(Occupancy):
    date_from: date = Field(description="First day included")
    date_to: date = Field(description="Last day included")
    currency: str = Field(description="ISO 4217 currency", examples=["BOB"])
    showtimes: int = Field(description="Scheduled showtimes", examples=[40])
    movies: list[MovieRevenue] = Field(description="Movies by revenue, highest first")

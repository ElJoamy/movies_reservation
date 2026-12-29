from pydantic import BaseModel, Field

from src.schemas.common.fields import Day, Id
from src.schemas.common.pagination import PageParams


class DateRange(BaseModel):
    date_from: Day = Field(
        description="First showtime day, in the cinema timezone",
        examples=["2030-05-01"],
    )
    date_to: Day = Field(
        description="Last showtime day, included; at most 366 days",
        examples=["2030-05-31"],
    )


class ShowtimeReportFilters(DateRange, PageParams):
    movie_id: Id | None = Field(default=None, description="Only this movie")

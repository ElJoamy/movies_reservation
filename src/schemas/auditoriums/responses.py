from pydantic import Field

from src.schemas.common.fields import OrmModel


class AuditoriumSummary(OrmModel):
    id: int = Field(description="Auditorium identifier", examples=[1])
    name: str = Field(description="Auditorium name", examples=["Room 1"])


class AuditoriumResponse(AuditoriumSummary):
    row_count: int = Field(description="Number of rows", examples=[8])
    seats_per_row: int = Field(description="Seats in every row", examples=[12])
    capacity: int = Field(description="Total seats", examples=[96])

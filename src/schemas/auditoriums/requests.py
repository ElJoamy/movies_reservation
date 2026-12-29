from pydantic import Field

from src.schemas.common.fields import Name, RequestModel


class AuditoriumCreateRequest(RequestModel):
    name: Name = Field(description="Unique auditorium name", examples=["Room 1"])
    row_count: int = Field(
        ge=1, le=26, description="Rows, labelled from A", examples=[8]
    )
    seats_per_row: int = Field(
        ge=1, le=50, description="Seats in every row", examples=[12]
    )


class AuditoriumUpdateRequest(RequestModel):
    name: Name = Field(description="New unique name", examples=["Room 1 - 3D"])

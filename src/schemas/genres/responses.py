from pydantic import Field

from src.schemas.common.fields import OrmModel


class GenreResponse(OrmModel):
    id: int = Field(description="Genre identifier", examples=[1])
    name: str = Field(description="Genre name", examples=["Science fiction"])

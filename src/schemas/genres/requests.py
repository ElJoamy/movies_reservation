from pydantic import Field

from src.schemas.common.fields import Name, RequestModel


class GenreRequest(RequestModel):
    name: Name = Field(description="Unique genre name", examples=["Science fiction"])

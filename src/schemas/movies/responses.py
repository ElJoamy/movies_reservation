from pydantic import Field

from src.schemas.common.fields import OrmModel
from src.schemas.genres.responses import GenreResponse

_POSTER = "http(s) address of the poster image"


class MovieSummary(OrmModel):
    id: int = Field(description="Movie identifier", examples=[3])
    title: str = Field(description="Movie title", examples=["Arrival"])
    duration_minutes: int = Field(description="Length in minutes", examples=[116])
    poster_url: str | None = Field(
        description=_POSTER, examples=["https://images.example.com/arrival.jpg"]
    )


class MovieResponse(MovieSummary):
    description: str | None = Field(description="Synopsis")
    year: int | None = Field(description="Release year", examples=[2016])
    director: str | None = Field(description="Director", examples=["Denis Villeneuve"])
    genres: list[GenreResponse] = Field(description="Genres sorted by name")

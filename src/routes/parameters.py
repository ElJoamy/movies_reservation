"""Path parameters shared by the routes."""

from typing import Annotated
from uuid import UUID

from fastapi import Path

from src.schemas.common.fields import Id

UserId = Annotated[UUID, Path(description="User identifier")]
SessionId = Annotated[UUID, Path(description="Session identifier")]
GenreId = Annotated[Id, Path(description="Genre identifier")]
MovieId = Annotated[Id, Path(description="Movie identifier")]
AuditoriumId = Annotated[Id, Path(description="Auditorium identifier")]
ShowtimeId = Annotated[Id, Path(description="Showtime identifier")]
ReservationId = Annotated[UUID, Path(description="Reservation identifier")]

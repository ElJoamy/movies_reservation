from fastapi import APIRouter

from src.dependencies import AdminUser, DbSession
from src.routes.access import ADMIN_WRITE
from src.routes.parameters import MovieId
from src.schemas.common.api_responses import error_responses
from src.services.movies import movie_service
from src.utils.errors import MovieInUseError, MovieNotFoundError

router = APIRouter()

_DESCRIPTION = """
Only movies that never had showtimes can be deleted, to keep the sales history.
"""


@router.delete(
    "/{movie_id}",
    operation_id="deleteMovie",
    summary="Delete a movie (admin)",
    description=_DESCRIPTION,
    status_code=204,
    responses=error_responses(*ADMIN_WRITE, MovieNotFoundError, MovieInUseError),
)
async def delete_movie(movie_id: MovieId, _: AdminUser, db: DbSession) -> None:
    await movie_service.delete_movie(db, movie_id)

from fastapi import APIRouter

from src.dependencies import AdminUser, DbSession
from src.routes.access import ADMIN_WRITE
from src.routes.parameters import GenreId
from src.schemas.common.api_responses import error_responses
from src.services.genres import genre_service
from src.utils.errors import GenreInUseError, GenreNotFoundError

router = APIRouter()

_DESCRIPTION = """
Only genres without movies can be deleted.
"""


@router.delete(
    "/{genre_id}",
    operation_id="deleteGenre",
    summary="Delete a genre (admin)",
    description=_DESCRIPTION,
    status_code=204,
    responses=error_responses(*ADMIN_WRITE, GenreNotFoundError, GenreInUseError),
)
async def delete_genre(genre_id: GenreId, _: AdminUser, db: DbSession) -> None:
    await genre_service.delete_genre(db, genre_id)

from fastapi import APIRouter

from src.dependencies import AdminUser, DbSession
from src.routes.access import ADMIN_WRITE
from src.routes.parameters import ShowtimeId
from src.schemas.common.api_responses import error_responses
from src.services.showtimes import showtime_service
from src.utils.errors import ShowtimeHasReservationsError, ShowtimeNotFoundError

router = APIRouter()

_DESCRIPTION = """
Only showtimes that never had reservations can be deleted; cancel the others.
"""


@router.delete(
    "/showtimes/{showtime_id}",
    operation_id="deleteShowtime",
    summary="Delete a showtime (admin)",
    description=_DESCRIPTION,
    status_code=204,
    responses=error_responses(
        *ADMIN_WRITE, ShowtimeNotFoundError, ShowtimeHasReservationsError
    ),
)
async def delete_showtime(showtime_id: ShowtimeId, _: AdminUser, db: DbSession) -> None:
    await showtime_service.delete_showtime(db, showtime_id)

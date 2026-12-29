from fastapi import APIRouter

from src.dependencies import AdminUser, DbSession
from src.routes.access import ADMIN_WRITE
from src.routes.parameters import AuditoriumId
from src.schemas.common.api_responses import error_responses
from src.services.auditoriums import auditorium_service
from src.utils.errors import AuditoriumInUseError, AuditoriumNotFoundError

router = APIRouter()

_DESCRIPTION = """
Only auditoriums that never had showtimes can be deleted.
"""


@router.delete(
    "/{auditorium_id}",
    operation_id="deleteAuditorium",
    summary="Delete an auditorium (admin)",
    description=_DESCRIPTION,
    status_code=204,
    responses=error_responses(
        *ADMIN_WRITE, AuditoriumNotFoundError, AuditoriumInUseError
    ),
)
async def delete_auditorium(
    auditorium_id: AuditoriumId, _: AdminUser, db: DbSession
) -> None:
    await auditorium_service.delete_auditorium(db, auditorium_id)

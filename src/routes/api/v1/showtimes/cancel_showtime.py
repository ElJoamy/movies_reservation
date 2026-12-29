from fastapi import APIRouter

from src.dependencies import AdminUser, DbSession
from src.routes.access import ADMIN_WRITE
from src.routes.parameters import ShowtimeId
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.showtimes.responses import ShowtimeCancellation
from src.schemas.showtimes.responses_examples import CANCEL_SHOWTIME_EXAMPLES
from src.services.showtimes import showtime_service
from src.utils.errors import ShowtimeNotEditableError, ShowtimeNotFoundError

router = APIRouter()

_DESCRIPTION = """
Cancels an upcoming showtime together with its confirmed reservations. The history
remains, and the auditorium becomes free at that time.
"""


@router.post(
    "/showtimes/{showtime_id}/cancel",
    operation_id="cancelShowtime",
    summary="Cancel a showtime (admin)",
    description=_DESCRIPTION,
    response_model=BaseResponse[ShowtimeCancellation],
    responses={
        **success_response(200, CANCEL_SHOWTIME_EXAMPLES),
        **error_responses(
            *ADMIN_WRITE, ShowtimeNotFoundError, ShowtimeNotEditableError
        ),
    },
)
async def cancel_showtime(
    showtime_id: ShowtimeId, _: AdminUser, db: DbSession
) -> BaseResponse[ShowtimeCancellation]:
    cancelled = await showtime_service.cancel_showtime(db, showtime_id)
    data = ShowtimeCancellation(
        showtime_id=showtime_id, cancelled_reservations=cancelled
    )
    return BaseResponse.ok(data, "Showtime cancelled")

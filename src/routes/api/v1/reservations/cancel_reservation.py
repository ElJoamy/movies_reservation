from fastapi import APIRouter

from src.dependencies import CurrentUser, DbSession
from src.routes.access import WRITE
from src.routes.parameters import ReservationId
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.reservations.responses import ReservationResponse
from src.schemas.reservations.responses_examples import CANCEL_RESERVATION_EXAMPLES
from src.services.reservations import reservation_service
from src.utils.errors import ReservationNotCancellableError, ReservationNotFoundError

router = APIRouter()

_DESCRIPTION = """
Cancels a confirmed reservation before the showtime starts and frees its seats. The
reservation remains in the history.
"""


@router.post(
    "/reservations/{reservation_id}/cancel",
    operation_id="cancelReservation",
    summary="Cancel my reservation",
    description=_DESCRIPTION,
    response_model=BaseResponse[ReservationResponse],
    responses={
        **success_response(200, CANCEL_RESERVATION_EXAMPLES),
        **error_responses(
            *WRITE, ReservationNotFoundError, ReservationNotCancellableError
        ),
    },
)
async def cancel_reservation(
    reservation_id: ReservationId, user: CurrentUser, db: DbSession
) -> BaseResponse[ReservationResponse]:
    reservation = await reservation_service.cancel_reservation(
        db, user, str(reservation_id)
    )
    return BaseResponse.ok(ReservationResponse.of(reservation), "Reservation cancelled")

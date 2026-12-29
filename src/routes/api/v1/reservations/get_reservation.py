from fastapi import APIRouter

from src.dependencies import CurrentUser, DbSession
from src.routes.access import READ
from src.routes.parameters import ReservationId
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.reservations.responses import ReservationResponse
from src.schemas.reservations.responses_examples import GET_RESERVATION_EXAMPLES
from src.services.reservations import reservation_service
from src.utils.errors import ReservationNotFoundError

router = APIRouter()

_DESCRIPTION = """
Users can read their own reservations and admins any of them; others answer `404`.
"""


@router.get(
    "/reservations/{reservation_id}",
    operation_id="getReservation",
    summary="Get a reservation",
    description=_DESCRIPTION,
    response_model=BaseResponse[ReservationResponse],
    responses={
        **success_response(200, GET_RESERVATION_EXAMPLES),
        **error_responses(*READ, ReservationNotFoundError),
    },
)
async def get_reservation(
    reservation_id: ReservationId, user: CurrentUser, db: DbSession
) -> BaseResponse[ReservationResponse]:
    reservation = await reservation_service.get_reservation(
        db, user, str(reservation_id)
    )
    return BaseResponse.ok(ReservationResponse.of(reservation), "Reservation retrieved")

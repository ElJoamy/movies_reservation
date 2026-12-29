from typing import Annotated

from fastapi import APIRouter, Body

from src.config.settings import get_cinema_settings
from src.dependencies import CurrentUser, DbSession
from src.routes.access import WRITE
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.reservations.requests import ReservationCreateRequest
from src.schemas.reservations.requests_examples import CREATE_RESERVATION_REQUESTS
from src.schemas.reservations.responses import ReservationResponse
from src.schemas.reservations.responses_examples import CREATE_RESERVATION_EXAMPLES
from src.services.reservations import reservation_service
from src.utils.errors import (
    SeatLimitError,
    SeatNotFoundError,
    SeatsUnavailableError,
    ShowtimeNotBookableError,
    ShowtimeNotFoundError,
)

router = APIRouter()

_DESCRIPTION = f"""
Reserves every seat or none. When two people ask for the same seat, only one
receives it and the other gets `409 seats_unavailable`.

Each user can hold up to {get_cinema_settings().max_seats_per_user} seats in a showtime,
adding all their reservations. Cancelled seats do not count.

The price of the showtime is stored in the reservation and does not change later.
"""


@router.post(
    "/reservations",
    operation_id="createReservation",
    summary="Reserve seats",
    description=_DESCRIPTION,
    status_code=201,
    response_model=BaseResponse[ReservationResponse],
    responses={
        **success_response(201, CREATE_RESERVATION_EXAMPLES),
        **error_responses(
            *WRITE,
            ShowtimeNotFoundError,
            SeatNotFoundError,
            SeatsUnavailableError,
            SeatLimitError,
            ShowtimeNotBookableError,
        ),
    },
)
async def create_reservation(
    request: Annotated[
        ReservationCreateRequest, Body(openapi_examples=CREATE_RESERVATION_REQUESTS)
    ],
    user: CurrentUser,
    db: DbSession,
) -> BaseResponse[ReservationResponse]:
    reservation = await reservation_service.create_reservation(db, user, request)
    return BaseResponse.ok(ReservationResponse.of(reservation), "Seats reserved")

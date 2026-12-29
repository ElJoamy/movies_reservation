from fastapi import APIRouter

from src.dependencies import CurrentUser, DbSession
from src.routes.access import READ
from src.routes.parameters import ShowtimeId
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.showtimes.responses import (
    SeatAvailability,
    SeatMapResponse,
    SeatResponse,
)
from src.schemas.showtimes.responses_examples import GET_SEAT_MAP_EXAMPLES
from src.services.showtimes import showtime_service
from src.utils.errors import ShowtimeNotFoundError

router = APIRouter()

_DESCRIPTION = """
Returns every seat and whether it can be reserved now. Availability can change
before the reservation is sent; the reservation is what guarantees the seats.
"""


@router.get(
    "/showtimes/{showtime_id}/seats",
    operation_id="getSeatMap",
    summary="Get the seats of a showtime",
    description=_DESCRIPTION,
    response_model=BaseResponse[SeatMapResponse],
    responses={
        **success_response(200, GET_SEAT_MAP_EXAMPLES),
        **error_responses(*READ, ShowtimeNotFoundError),
    },
)
async def get_seat_map(
    showtime_id: ShowtimeId, _: CurrentUser, db: DbSession
) -> BaseResponse[SeatMapResponse]:
    showtime, seats, reserved = await showtime_service.get_seat_map(db, showtime_id)
    bookable = showtime.is_bookable
    seat_map = SeatMapResponse(
        showtime_id=showtime.id,
        capacity=len(seats),
        available_seats=len(seats) - len(reserved),
        seats=[
            SeatAvailability(
                **dict(SeatResponse.model_validate(seat)),
                available=bookable and seat.id not in reserved,
            )
            for seat in seats
        ],
    )
    return BaseResponse.ok(seat_map, "Seats retrieved")

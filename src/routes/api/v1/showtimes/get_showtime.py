from fastapi import APIRouter

from src.dependencies import CurrentUser, DbSession
from src.routes.access import READ
from src.routes.parameters import ShowtimeId
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.showtimes.responses import ShowtimeResponse
from src.schemas.showtimes.responses_examples import GET_SHOWTIME_EXAMPLES
from src.services.showtimes import showtime_service
from src.utils.errors import ShowtimeNotFoundError

router = APIRouter()

_DESCRIPTION = """
Returns the showtime with its movie, auditorium, price and free seats.
"""


@router.get(
    "/showtimes/{showtime_id}",
    operation_id="getShowtime",
    summary="Get a showtime",
    description=_DESCRIPTION,
    response_model=BaseResponse[ShowtimeResponse],
    responses={
        **success_response(200, GET_SHOWTIME_EXAMPLES),
        **error_responses(*READ, ShowtimeNotFoundError),
    },
)
async def get_showtime(
    showtime_id: ShowtimeId, _: CurrentUser, db: DbSession
) -> BaseResponse[ShowtimeResponse]:
    showtime = await showtime_service.get_showtime(db, showtime_id)
    return BaseResponse.ok(ShowtimeResponse.of(*showtime), "Showtime retrieved")

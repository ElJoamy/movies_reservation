from typing import Annotated

from fastapi import APIRouter, Body

from src.dependencies import AdminUser, DbSession
from src.routes.access import ADMIN_WRITE
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.showtimes.requests import ShowtimeCreateRequest
from src.schemas.showtimes.requests_examples import CREATE_SHOWTIME_REQUESTS
from src.schemas.showtimes.responses import ShowtimeResponse
from src.schemas.showtimes.responses_examples import CREATE_SHOWTIME_EXAMPLES
from src.services.showtimes import showtime_service
from src.utils.errors import (
    AuditoriumNotFoundError,
    MovieNotFoundError,
    ShowtimeOverlapError,
    ShowtimeTooSoonError,
)

router = APIRouter()

_DESCRIPTION = """
The end is the start plus the movie duration. The showtime needs a minimum notice
and cannot overlap another one in the same auditorium, counting the cleaning time.
"""


@router.post(
    "/showtimes",
    operation_id="createShowtime",
    summary="Schedule a showtime (admin)",
    description=_DESCRIPTION,
    status_code=201,
    response_model=BaseResponse[ShowtimeResponse],
    responses={
        **success_response(201, CREATE_SHOWTIME_EXAMPLES),
        **error_responses(
            *ADMIN_WRITE,
            MovieNotFoundError,
            AuditoriumNotFoundError,
            ShowtimeOverlapError,
            ShowtimeTooSoonError,
        ),
    },
)
async def create_showtime(
    request: Annotated[
        ShowtimeCreateRequest, Body(openapi_examples=CREATE_SHOWTIME_REQUESTS)
    ],
    _: AdminUser,
    db: DbSession,
) -> BaseResponse[ShowtimeResponse]:
    showtime = await showtime_service.create_showtime(db, request)
    return BaseResponse.ok(ShowtimeResponse.of(*showtime), "Showtime scheduled")

from typing import Annotated

from fastapi import APIRouter, Body

from src.dependencies import AdminUser, DbSession
from src.routes.access import ADMIN_WRITE
from src.routes.parameters import ShowtimeId
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.showtimes.requests import ShowtimeUpdateRequest
from src.schemas.showtimes.requests_examples import UPDATE_SHOWTIME_REQUESTS
from src.schemas.showtimes.responses import ShowtimeResponse
from src.schemas.showtimes.responses_examples import UPDATE_SHOWTIME_EXAMPLES
from src.services.showtimes import showtime_service
from src.utils.errors import (
    ShowtimeHasReservationsError,
    ShowtimeNotEditableError,
    ShowtimeNotFoundError,
    ShowtimeOverlapError,
    ShowtimeTooSoonError,
)

router = APIRouter()

_DESCRIPTION = """
Only scheduled showtimes that have not started can change. The start is locked once
there are reservations; a new price only applies to later reservations.
"""


@router.patch(
    "/showtimes/{showtime_id}",
    operation_id="updateShowtime",
    summary="Update a showtime (admin)",
    description=_DESCRIPTION,
    response_model=BaseResponse[ShowtimeResponse],
    responses={
        **success_response(200, UPDATE_SHOWTIME_EXAMPLES),
        **error_responses(
            *ADMIN_WRITE,
            ShowtimeNotFoundError,
            ShowtimeNotEditableError,
            ShowtimeHasReservationsError,
            ShowtimeOverlapError,
            ShowtimeTooSoonError,
        ),
    },
)
async def update_showtime(
    showtime_id: ShowtimeId,
    request: Annotated[
        ShowtimeUpdateRequest, Body(openapi_examples=UPDATE_SHOWTIME_REQUESTS)
    ],
    _: AdminUser,
    db: DbSession,
) -> BaseResponse[ShowtimeResponse]:
    showtime = await showtime_service.update_showtime(db, showtime_id, request)
    return BaseResponse.ok(ShowtimeResponse.of(*showtime), "Showtime updated")

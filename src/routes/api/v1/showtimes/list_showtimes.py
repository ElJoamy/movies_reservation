from typing import Annotated

from fastapi import APIRouter, Query

from src.dependencies import CurrentUser, DbSession
from src.routes.access import READ
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.common.pagination import Page
from src.schemas.showtimes.requests import ShowtimeFilters
from src.schemas.showtimes.responses import ShowtimeResponse
from src.schemas.showtimes.responses_examples import LIST_SHOWTIMES_EXAMPLES
from src.services.showtimes import showtime_service

router = APIRouter()

_DESCRIPTION = """
Pages through the showtimes by start, cancelled ones included, optionally by
day or movie.
"""


@router.get(
    "/showtimes",
    operation_id="listShowtimes",
    summary="List showtimes",
    description=_DESCRIPTION,
    response_model=BaseResponse[Page[ShowtimeResponse]],
    responses={
        **success_response(200, LIST_SHOWTIMES_EXAMPLES),
        **error_responses(*READ),
    },
)
async def list_showtimes(
    filters: Annotated[ShowtimeFilters, Query()], _: CurrentUser, db: DbSession
) -> BaseResponse[Page[ShowtimeResponse]]:
    rows, total = await showtime_service.search_showtimes(
        db, filters, filters.day, filters.movie_id
    )
    page = Page.build([ShowtimeResponse.of(*row) for row in rows], total, filters)
    return BaseResponse.ok(page, "Showtimes retrieved")

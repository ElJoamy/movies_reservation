from typing import Annotated

from fastapi import APIRouter, Query

from src.config.settings import get_cinema_settings
from src.dependencies import CurrentUser, DbSession
from src.routes.access import READ
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.common.fields import Day
from src.schemas.movies.responses import MovieResponse
from src.schemas.showtimes.responses import (
    BillboardMovie,
    BillboardResponse,
    ShowtimeSlot,
)
from src.schemas.showtimes.responses_examples import GET_BILLBOARD_EXAMPLES
from src.services.showtimes import showtime_service

router = APIRouter()

_DESCRIPTION = """
Returns the movies with scheduled showtimes on a calendar day of the cinema, each
one with its showtimes and free seats. Without `date` it uses the current day.
"""

BillboardDay = Annotated[
    Day | None,
    Query(
        alias="date",
        description="Day in the cinema timezone; today by default",
        examples=["2030-05-20"],
    ),
]


@router.get(
    "/billboard",
    operation_id="getBillboard",
    summary="Get the movies and showtimes of a day",
    description=_DESCRIPTION,
    response_model=BaseResponse[BillboardResponse],
    responses={
        **success_response(200, GET_BILLBOARD_EXAMPLES),
        **error_responses(*READ),
    },
)
async def get_billboard(
    _: CurrentUser, db: DbSession, day: BillboardDay = None
) -> BaseResponse[BillboardResponse]:
    shown, movies = await showtime_service.get_billboard(db, day)
    billboard = BillboardResponse(
        date=shown,
        timezone=get_cinema_settings().timezone,
        movies=[
            BillboardMovie(
                **dict(MovieResponse.model_validate(movie)),
                showtimes=[ShowtimeSlot.slot(*slot) for slot in slots],
            )
            for movie, slots in movies
        ],
    )
    return BaseResponse.ok(billboard, "Billboard retrieved")

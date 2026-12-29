from typing import Annotated

from fastapi import APIRouter, Body

from src.dependencies import AdminUser, DbSession
from src.routes.access import ADMIN_WRITE
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.movies.requests import MovieCreateRequest
from src.schemas.movies.requests_examples import CREATE_MOVIE_REQUESTS
from src.schemas.movies.responses import MovieResponse
from src.schemas.movies.responses_examples import CREATE_MOVIE_EXAMPLES
from src.services.movies import movie_service
from src.utils.errors import GenreNotFoundError

router = APIRouter()

_DESCRIPTION = """
Every genre must exist. The duration is required because it defines when each
showtime ends.
"""


@router.post(
    "",
    operation_id="createMovie",
    summary="Create a movie (admin)",
    description=_DESCRIPTION,
    status_code=201,
    response_model=BaseResponse[MovieResponse],
    responses={
        **success_response(201, CREATE_MOVIE_EXAMPLES),
        **error_responses(*ADMIN_WRITE, GenreNotFoundError),
    },
)
async def create_movie(
    request: Annotated[
        MovieCreateRequest, Body(openapi_examples=CREATE_MOVIE_REQUESTS)
    ],
    _: AdminUser,
    db: DbSession,
) -> BaseResponse[MovieResponse]:
    movie = await movie_service.create_movie(db, request)
    return BaseResponse.ok(MovieResponse.model_validate(movie), "Movie created")

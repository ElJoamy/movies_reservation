from typing import Annotated

from fastapi import APIRouter, Body

from src.dependencies import AdminUser, DbSession
from src.routes.access import ADMIN_WRITE
from src.routes.parameters import MovieId
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.movies.requests import MovieUpdateRequest
from src.schemas.movies.requests_examples import UPDATE_MOVIE_REQUESTS
from src.schemas.movies.responses import MovieResponse
from src.schemas.movies.responses_examples import UPDATE_MOVIE_EXAMPLES
from src.services.movies import movie_service
from src.utils.errors import (
    GenreNotFoundError,
    MovieDurationLockedError,
    MovieNotFoundError,
)

router = APIRouter()

_DESCRIPTION = """
Changes only the fields sent; `genre_ids` replaces the whole list. The duration is
locked while the movie has showtimes that have not finished.
"""


@router.patch(
    "/{movie_id}",
    operation_id="updateMovie",
    summary="Update a movie (admin)",
    description=_DESCRIPTION,
    response_model=BaseResponse[MovieResponse],
    responses={
        **success_response(200, UPDATE_MOVIE_EXAMPLES),
        **error_responses(
            *ADMIN_WRITE,
            MovieNotFoundError,
            GenreNotFoundError,
            MovieDurationLockedError,
        ),
    },
)
async def update_movie(
    movie_id: MovieId,
    request: Annotated[
        MovieUpdateRequest, Body(openapi_examples=UPDATE_MOVIE_REQUESTS)
    ],
    _: AdminUser,
    db: DbSession,
) -> BaseResponse[MovieResponse]:
    movie = await movie_service.update_movie(db, movie_id, request)
    return BaseResponse.ok(MovieResponse.model_validate(movie), "Movie updated")

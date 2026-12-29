from fastapi import APIRouter

from src.dependencies import CurrentUser, DbSession
from src.routes.access import READ
from src.routes.parameters import MovieId
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.movies.responses import MovieResponse
from src.schemas.movies.responses_examples import GET_MOVIE_EXAMPLES
from src.services.movies import movie_service
from src.utils.errors import MovieNotFoundError

router = APIRouter()

_DESCRIPTION = """
Returns the movie with its genres. Its showtimes are in `GET /showtimes?movie_id=`.
"""


@router.get(
    "/{movie_id}",
    operation_id="getMovie",
    summary="Get a movie",
    description=_DESCRIPTION,
    response_model=BaseResponse[MovieResponse],
    responses={
        **success_response(200, GET_MOVIE_EXAMPLES),
        **error_responses(*READ, MovieNotFoundError),
    },
)
async def get_movie(
    movie_id: MovieId, _: CurrentUser, db: DbSession
) -> BaseResponse[MovieResponse]:
    movie = await movie_service.get_movie(db, movie_id)
    return BaseResponse.ok(MovieResponse.model_validate(movie), "Movie retrieved")

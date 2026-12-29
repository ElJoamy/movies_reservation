from typing import Annotated

from fastapi import APIRouter, Query

from src.dependencies import CurrentUser, DbSession
from src.routes.access import READ
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.common.pagination import Page
from src.schemas.movies.requests import MovieFilters
from src.schemas.movies.responses import MovieResponse
from src.schemas.movies.responses_examples import LIST_MOVIES_EXAMPLES
from src.services.movies import movie_service

router = APIRouter()

_DESCRIPTION = """
Pages through the catalog by title, optionally by part of the title or by genre.
"""


@router.get(
    "",
    operation_id="listMovies",
    summary="List movies",
    description=_DESCRIPTION,
    response_model=BaseResponse[Page[MovieResponse]],
    responses={
        **success_response(200, LIST_MOVIES_EXAMPLES),
        **error_responses(*READ),
    },
)
async def list_movies(
    filters: Annotated[MovieFilters, Query()], _: CurrentUser, db: DbSession
) -> BaseResponse[Page[MovieResponse]]:
    rows, total = await movie_service.search_movies(
        db, filters, filters.search, filters.genre_id
    )
    page = Page.build(
        [MovieResponse.model_validate(row) for row in rows], total, filters
    )
    return BaseResponse.ok(page, "Movies retrieved")

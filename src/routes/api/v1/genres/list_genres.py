from fastapi import APIRouter

from src.dependencies import CurrentUser, DbSession
from src.routes.access import READ
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.genres.responses import GenreResponse
from src.schemas.genres.responses_examples import LIST_GENRES_EXAMPLES
from src.services.genres import genre_service

router = APIRouter()

_DESCRIPTION = """
Returns every genre by name.
"""


@router.get(
    "",
    operation_id="listGenres",
    summary="List genres",
    description=_DESCRIPTION,
    response_model=BaseResponse[list[GenreResponse]],
    responses={
        **success_response(200, LIST_GENRES_EXAMPLES),
        **error_responses(*READ),
    },
)
async def list_genres(
    _: CurrentUser, db: DbSession
) -> BaseResponse[list[GenreResponse]]:
    rows = [
        GenreResponse.model_validate(row) for row in await genre_service.list_genres(db)
    ]
    return BaseResponse.ok(rows, "Genres retrieved")

from typing import Annotated

from fastapi import APIRouter, Body

from src.dependencies import AdminUser, DbSession
from src.routes.access import ADMIN_WRITE
from src.routes.parameters import GenreId
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.genres.requests import GenreRequest
from src.schemas.genres.requests_examples import RENAME_GENRE_REQUESTS
from src.schemas.genres.responses import GenreResponse
from src.schemas.genres.responses_examples import RENAME_GENRE_EXAMPLES
from src.services.genres import genre_service
from src.utils.errors import GenreExistsError, GenreNotFoundError

router = APIRouter()

_DESCRIPTION = """
The new name appears in every movie of the genre.
"""


@router.put(
    "/{genre_id}",
    operation_id="renameGenre",
    summary="Rename a genre (admin)",
    description=_DESCRIPTION,
    response_model=BaseResponse[GenreResponse],
    responses={
        **success_response(200, RENAME_GENRE_EXAMPLES),
        **error_responses(*ADMIN_WRITE, GenreNotFoundError, GenreExistsError),
    },
)
async def rename_genre(
    genre_id: GenreId,
    request: Annotated[GenreRequest, Body(openapi_examples=RENAME_GENRE_REQUESTS)],
    _: AdminUser,
    db: DbSession,
) -> BaseResponse[GenreResponse]:
    genre = await genre_service.rename_genre(db, genre_id, request.name)
    return BaseResponse.ok(GenreResponse.model_validate(genre), "Genre updated")

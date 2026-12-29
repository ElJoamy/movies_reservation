from typing import Annotated

from fastapi import APIRouter, Body

from src.dependencies import AdminUser, DbSession
from src.routes.access import ADMIN_WRITE
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.genres.requests import GenreRequest
from src.schemas.genres.requests_examples import CREATE_GENRE_REQUESTS
from src.schemas.genres.responses import GenreResponse
from src.schemas.genres.responses_examples import CREATE_GENRE_EXAMPLES
from src.services.genres import genre_service
from src.utils.errors import GenreExistsError

router = APIRouter()

_DESCRIPTION = """
Names are unique without distinguishing upper case or accents.
"""


@router.post(
    "",
    operation_id="createGenre",
    summary="Create a genre (admin)",
    description=_DESCRIPTION,
    status_code=201,
    response_model=BaseResponse[GenreResponse],
    responses={
        **success_response(201, CREATE_GENRE_EXAMPLES),
        **error_responses(*ADMIN_WRITE, GenreExistsError),
    },
)
async def create_genre(
    request: Annotated[GenreRequest, Body(openapi_examples=CREATE_GENRE_REQUESTS)],
    _: AdminUser,
    db: DbSession,
) -> BaseResponse[GenreResponse]:
    genre = await genre_service.create_genre(db, request.name)
    return BaseResponse.ok(GenreResponse.model_validate(genre), "Genre created")

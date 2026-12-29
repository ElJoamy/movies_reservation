from typing import Annotated

from fastapi import APIRouter, Body

from src.dependencies import AdminUser, DbSession
from src.routes.access import ADMIN_WRITE
from src.schemas.auditoriums.requests import AuditoriumCreateRequest
from src.schemas.auditoriums.requests_examples import CREATE_AUDITORIUM_REQUESTS
from src.schemas.auditoriums.responses import AuditoriumResponse
from src.schemas.auditoriums.responses_examples import CREATE_AUDITORIUM_EXAMPLES
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.services.auditoriums import auditorium_service
from src.utils.errors import AuditoriumExistsError

router = APIRouter()

_DESCRIPTION = """
Creates the auditorium and its seats: rows from `A`, numbers from `1`. The layout
cannot change later, because reservations refer to its seats.
"""


@router.post(
    "",
    operation_id="createAuditorium",
    summary="Create an auditorium (admin)",
    description=_DESCRIPTION,
    status_code=201,
    response_model=BaseResponse[AuditoriumResponse],
    responses={
        **success_response(201, CREATE_AUDITORIUM_EXAMPLES),
        **error_responses(*ADMIN_WRITE, AuditoriumExistsError),
    },
)
async def create_auditorium(
    request: Annotated[
        AuditoriumCreateRequest, Body(openapi_examples=CREATE_AUDITORIUM_REQUESTS)
    ],
    _: AdminUser,
    db: DbSession,
) -> BaseResponse[AuditoriumResponse]:
    auditorium = await auditorium_service.create_auditorium(db, request)
    data = AuditoriumResponse.model_validate(auditorium)
    return BaseResponse.ok(data, "Auditorium created")

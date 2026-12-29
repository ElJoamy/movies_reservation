from typing import Annotated

from fastapi import APIRouter, Body

from src.dependencies import AdminUser, DbSession
from src.routes.access import ADMIN_WRITE
from src.routes.parameters import AuditoriumId
from src.schemas.auditoriums.requests import AuditoriumUpdateRequest
from src.schemas.auditoriums.requests_examples import RENAME_AUDITORIUM_REQUESTS
from src.schemas.auditoriums.responses import AuditoriumResponse
from src.schemas.auditoriums.responses_examples import RENAME_AUDITORIUM_EXAMPLES
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.services.auditoriums import auditorium_service
from src.utils.errors import AuditoriumExistsError, AuditoriumNotFoundError

router = APIRouter()

_DESCRIPTION = """
Only the name can change.
"""


@router.patch(
    "/{auditorium_id}",
    operation_id="renameAuditorium",
    summary="Rename an auditorium (admin)",
    description=_DESCRIPTION,
    response_model=BaseResponse[AuditoriumResponse],
    responses={
        **success_response(200, RENAME_AUDITORIUM_EXAMPLES),
        **error_responses(*ADMIN_WRITE, AuditoriumNotFoundError, AuditoriumExistsError),
    },
)
async def rename_auditorium(
    auditorium_id: AuditoriumId,
    request: Annotated[
        AuditoriumUpdateRequest, Body(openapi_examples=RENAME_AUDITORIUM_REQUESTS)
    ],
    _: AdminUser,
    db: DbSession,
) -> BaseResponse[AuditoriumResponse]:
    auditorium = await auditorium_service.rename_auditorium(
        db, auditorium_id, request.name
    )
    data = AuditoriumResponse.model_validate(auditorium)
    return BaseResponse.ok(data, "Auditorium updated")

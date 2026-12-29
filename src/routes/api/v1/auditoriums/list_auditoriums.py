from fastapi import APIRouter

from src.dependencies import AdminUser, DbSession
from src.routes.access import ADMIN_READ
from src.schemas.auditoriums.responses import AuditoriumResponse
from src.schemas.auditoriums.responses_examples import LIST_AUDITORIUMS_EXAMPLES
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.services.auditoriums import auditorium_service

router = APIRouter()

_DESCRIPTION = """
Returns every auditorium by name.
"""


@router.get(
    "",
    operation_id="listAuditoriums",
    summary="List auditoriums (admin)",
    description=_DESCRIPTION,
    response_model=BaseResponse[list[AuditoriumResponse]],
    responses={
        **success_response(200, LIST_AUDITORIUMS_EXAMPLES),
        **error_responses(*ADMIN_READ),
    },
)
async def list_auditoriums(
    _: AdminUser, db: DbSession
) -> BaseResponse[list[AuditoriumResponse]]:
    rows = await auditorium_service.list_auditoriums(db)
    data = [AuditoriumResponse.model_validate(row) for row in rows]
    return BaseResponse.ok(data, "Auditoriums retrieved")

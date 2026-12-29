from typing import Annotated

from fastapi import APIRouter, Query

from src.dependencies import AdminUser, DbSession
from src.routes.access import ADMIN_READ
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.common.pagination import Page
from src.schemas.reservations.requests import AdminReservationFilters
from src.schemas.reservations.responses import AdminReservationResponse
from src.schemas.reservations.responses_examples import LIST_ALL_RESERVATIONS_EXAMPLES
from src.services.reservations import reservation_service

router = APIRouter()

_DESCRIPTION = """
Pages through the reservations of every user, newest first.
"""


@router.get(
    "/admin/reservations",
    operation_id="listAllReservations",
    summary="List every reservation (admin)",
    description=_DESCRIPTION,
    response_model=BaseResponse[Page[AdminReservationResponse]],
    responses={
        **success_response(200, LIST_ALL_RESERVATIONS_EXAMPLES),
        **error_responses(*ADMIN_READ),
    },
)
async def list_all_reservations(
    filters: Annotated[AdminReservationFilters, Query()],
    _: AdminUser,
    db: DbSession,
) -> BaseResponse[Page[AdminReservationResponse]]:
    rows, total = await reservation_service.search_reservations(db, filters)
    page = Page.build(
        [AdminReservationResponse.of(row) for row in rows], total, filters
    )
    return BaseResponse.ok(page, "Reservations retrieved")

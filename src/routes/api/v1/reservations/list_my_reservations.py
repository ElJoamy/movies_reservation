from typing import Annotated

from fastapi import APIRouter, Query

from src.dependencies import CurrentUser, DbSession
from src.routes.access import READ
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.common.pagination import Page
from src.schemas.reservations.requests import (
    AdminReservationFilters,
    ReservationFilters,
)
from src.schemas.reservations.responses import ReservationResponse
from src.schemas.reservations.responses_examples import LIST_MY_RESERVATIONS_EXAMPLES
from src.services.reservations import reservation_service

router = APIRouter()

_DESCRIPTION = """
Pages through the user's reservations, newest first.
"""


@router.get(
    "/reservations",
    operation_id="listMyReservations",
    summary="List my reservations",
    description=_DESCRIPTION,
    response_model=BaseResponse[Page[ReservationResponse]],
    responses={
        **success_response(200, LIST_MY_RESERVATIONS_EXAMPLES),
        **error_responses(*READ),
    },
)
async def list_my_reservations(
    filters: Annotated[ReservationFilters, Query()],
    user: CurrentUser,
    db: DbSession,
) -> BaseResponse[Page[ReservationResponse]]:
    rows, total = await reservation_service.search_reservations(
        db, AdminReservationFilters(**filters.model_dump(), user_id=user.public_id)
    )
    page = Page.build([ReservationResponse.of(row) for row in rows], total, filters)
    return BaseResponse.ok(page, "Reservations retrieved")

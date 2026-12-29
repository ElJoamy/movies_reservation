from typing import Annotated

from fastapi import APIRouter, Query

from src.dependencies import AdminUser, DbSession
from src.routes.access import ADMIN_READ
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.common.pagination import Page
from src.schemas.reports.requests import ShowtimeReportFilters
from src.schemas.reports.responses import ShowtimeReportRow
from src.schemas.reports.responses_examples import GET_SHOWTIME_REPORT_EXAMPLES
from src.services.reports import report_service
from src.utils.errors import InvalidDateRangeError

router = APIRouter()

_DESCRIPTION = """
Capacity, reserved seats, occupancy and revenue of each showtime that starts in the
range. Cancelled showtimes appear with zero reserved seats.
"""


@router.get(
    "/showtimes",
    operation_id="getShowtimeReport",
    summary="Report occupancy by showtime (admin)",
    description=_DESCRIPTION,
    response_model=BaseResponse[Page[ShowtimeReportRow]],
    responses={
        **success_response(200, GET_SHOWTIME_REPORT_EXAMPLES),
        **error_responses(*ADMIN_READ, InvalidDateRangeError),
    },
)
async def get_showtime_report(
    filters: Annotated[ShowtimeReportFilters, Query()], _: AdminUser, db: DbSession
) -> BaseResponse[Page[ShowtimeReportRow]]:
    rows, total = await report_service.get_showtime_report(db, filters)
    return BaseResponse.ok(Page.build(rows, total, filters), "Report generated")

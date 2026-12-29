from typing import Annotated

from fastapi import APIRouter, Query

from src.dependencies import AdminUser, DbSession
from src.routes.access import ADMIN_READ
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.reports.requests import DateRange
from src.schemas.reports.responses import RevenueReport
from src.schemas.reports.responses_examples import GET_REVENUE_REPORT_EXAMPLES
from src.services.reports import report_service
from src.utils.errors import InvalidDateRangeError

router = APIRouter()

_DESCRIPTION = """
Totals and revenue by movie for the showtimes that start in the range. Only
confirmed reservations of scheduled showtimes count.
"""


@router.get(
    "/revenue",
    operation_id="getRevenueReport",
    summary="Report revenue by movie (admin)",
    description=_DESCRIPTION,
    response_model=BaseResponse[RevenueReport],
    responses={
        **success_response(200, GET_REVENUE_REPORT_EXAMPLES),
        **error_responses(*ADMIN_READ, InvalidDateRangeError),
    },
)
async def get_revenue_report(
    period: Annotated[DateRange, Query()], _: AdminUser, db: DbSession
) -> BaseResponse[RevenueReport]:
    return BaseResponse.ok(
        await report_service.get_revenue_report(db, period), "Report generated"
    )

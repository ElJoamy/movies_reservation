from fastapi import APIRouter

from src.routes.api.v1.reports import get_revenue_report, get_showtime_report

_PREFIX = "/reports"

router = APIRouter()
router.include_router(get_revenue_report.router, prefix=_PREFIX)
router.include_router(get_showtime_report.router, prefix=_PREFIX)

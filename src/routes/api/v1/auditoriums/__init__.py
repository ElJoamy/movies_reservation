from fastapi import APIRouter

from src.routes.api.v1.auditoriums import (
    create_auditorium,
    delete_auditorium,
    list_auditoriums,
    rename_auditorium,
)

_PREFIX = "/auditoriums"

router = APIRouter()
router.include_router(create_auditorium.router, prefix=_PREFIX)
router.include_router(delete_auditorium.router, prefix=_PREFIX)
router.include_router(list_auditoriums.router, prefix=_PREFIX)
router.include_router(rename_auditorium.router, prefix=_PREFIX)

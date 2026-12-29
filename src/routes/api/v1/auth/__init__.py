from fastapi import APIRouter

from src.routes.api.v1.auth import login, logout, refresh, register

_PREFIX = "/auth"

router = APIRouter()
router.include_router(login.router, prefix=_PREFIX)
router.include_router(logout.router, prefix=_PREFIX)
router.include_router(refresh.router, prefix=_PREFIX)
router.include_router(register.router, prefix=_PREFIX)

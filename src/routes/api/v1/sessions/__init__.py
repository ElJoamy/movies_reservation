from fastapi import APIRouter

from src.routes.api.v1.sessions import (
    list_sessions,
    revoke_other_sessions,
    revoke_session,
)

_PREFIX = "/sessions"

router = APIRouter()
router.include_router(list_sessions.router, prefix=_PREFIX)
router.include_router(revoke_other_sessions.router, prefix=_PREFIX)
router.include_router(revoke_session.router, prefix=_PREFIX)

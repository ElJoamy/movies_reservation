from fastapi import APIRouter, Request, Response

from src.config.settings import get_jwt_settings
from src.dependencies import DbSession, RefreshToken
from src.schemas.common.api_responses import error_responses
from src.services.auth import session_service
from src.utils.cookies import ACCESS_COOKIE, CSRF_HEADER, clear_session_cookies
from src.utils.errors import CsrfError

router = APIRouter()

_DESCRIPTION = """
Closes the session, so its tokens stop working at once, and clears the cookies.
It also succeeds when the session had already expired.
"""


@router.post(
    "/logout",
    operation_id="logout",
    summary="End the session",
    description=_DESCRIPTION,
    status_code=204,
    responses=error_responses(CsrfError),
)
async def logout(
    request: Request, response: Response, db: DbSession, refresh: RefreshToken
) -> None:
    await session_service.logout(
        db,
        request.cookies.get(ACCESS_COOKIE),
        refresh,
        request.headers.get(CSRF_HEADER),
    )
    clear_session_cookies(response, get_jwt_settings())

from fastapi import APIRouter, Depends, Request, Response

from src.config.settings import get_jwt_settings
from src.dependencies import DbSession, Device, RefreshToken, limit_refresh
from src.schemas.auth.responses import SessionResponse
from src.schemas.auth.responses_examples import REFRESH_SESSION_EXAMPLES
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.users.responses import UserResponse
from src.services.auth import session_service
from src.utils.cookies import CSRF_HEADER, set_session_cookies
from src.utils.errors import CsrfError, NotAuthenticatedError, RateLimitedError

router = APIRouter()

_DESCRIPTION = """
Exchanges the refresh cookie for new cookies. Each refresh token works **once**;
a repeated one returns `401`, and closes the session unless it was a parallel request.
The CSRF value also changes.
"""


@router.post(
    "/refresh",
    operation_id="refreshSession",
    summary="Renew the session",
    description=_DESCRIPTION,
    response_model=BaseResponse[SessionResponse],
    dependencies=[Depends(limit_refresh)],
    responses={
        **success_response(200, REFRESH_SESSION_EXAMPLES),
        **error_responses(NotAuthenticatedError, CsrfError, RateLimitedError),
    },
)
async def refresh_session(
    request: Request,
    response: Response,
    db: DbSession,
    token: RefreshToken,
    device: Device,
) -> BaseResponse[SessionResponse]:
    user, tokens = await session_service.refresh_session(
        db, token, request.headers.get(CSRF_HEADER), device
    )
    set_session_cookies(response, tokens, get_jwt_settings())
    session = SessionResponse(user=UserResponse.of(user), csrf_token=tokens.csrf)
    return BaseResponse.ok(session, "Session renewed")

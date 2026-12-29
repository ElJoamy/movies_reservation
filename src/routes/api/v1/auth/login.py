from typing import Annotated

from fastapi import APIRouter, Body, Depends, Response

from src.config.settings import get_jwt_settings
from src.dependencies import ClientHost, DbSession, Device, limit_credentials
from src.schemas.auth.requests import LoginRequest
from src.schemas.auth.requests_examples import LOGIN_REQUESTS
from src.schemas.auth.responses import SessionResponse
from src.schemas.auth.responses_examples import LOGIN_EXAMPLES
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.users.responses import UserResponse
from src.services.auth import session_service
from src.utils.cookies import set_session_cookies
from src.utils.errors import InvalidCredentialsError, RateLimitedError

router = APIRouter()

_DESCRIPTION = """
Sets three cookies:

| Cookie | Readable by scripts | Purpose |
|---|---|---|
| `access_token` | No | Authenticates every request |
| `refresh_token` | No | Renews the session, only under `/api/v1/auth` |
| `csrf_token` | Yes | Value to return in `X-CSRF-Token` |

Send `X-CSRF-Token` on every `POST`, `PUT`, `PATCH` and `DELETE` made with a
session. After several failures with one account, this address receives `429` for
some minutes, whether the account exists or not.
"""


@router.post(
    "/login",
    operation_id="login",
    summary="Start a session",
    description=_DESCRIPTION,
    response_model=BaseResponse[SessionResponse],
    dependencies=[Depends(limit_credentials)],
    responses={
        **success_response(200, LOGIN_EXAMPLES),
        **error_responses(InvalidCredentialsError, RateLimitedError),
    },
)
async def login(
    request: Annotated[LoginRequest, Body(openapi_examples=LOGIN_REQUESTS)],
    response: Response,
    db: DbSession,
    host: ClientHost,
    device: Device,
) -> BaseResponse[SessionResponse]:
    user, tokens = await session_service.login(
        db, request.email, request.password.get_secret_value(), host, device
    )
    set_session_cookies(response, tokens, get_jwt_settings())
    session = SessionResponse(user=UserResponse.of(user), csrf_token=tokens.csrf)
    return BaseResponse.ok(session, "Session started")

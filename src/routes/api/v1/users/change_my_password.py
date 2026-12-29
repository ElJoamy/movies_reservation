from typing import Annotated

from fastapi import APIRouter, Body, Response

from src.config.settings import get_jwt_settings
from src.dependencies import CurrentUser, DbSession, Device
from src.routes.access import WRITE
from src.schemas.auth.responses import SessionResponse
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.users.requests import PasswordChangeRequest
from src.schemas.users.requests_examples import CHANGE_MY_PASSWORD_REQUESTS
from src.schemas.users.responses import UserResponse
from src.schemas.users.responses_examples import CHANGE_MY_PASSWORD_EXAMPLES
from src.services.users import user_service
from src.utils.cookies import set_session_cookies
from src.utils.errors import RateLimitedError, WrongPasswordError

router = APIRouter()

_DESCRIPTION = """
Requires the current password. Every other session of the user ends, and this one
receives new cookies and a new CSRF value. Repeated failures are blocked for some
minutes.
"""


@router.put(
    "/me/password",
    operation_id="changeMyPassword",
    summary="Change my password",
    description=_DESCRIPTION,
    response_model=BaseResponse[SessionResponse],
    responses={
        **success_response(200, CHANGE_MY_PASSWORD_EXAMPLES),
        **error_responses(*WRITE, WrongPasswordError, RateLimitedError),
    },
)
async def change_my_password(
    request: Annotated[
        PasswordChangeRequest, Body(openapi_examples=CHANGE_MY_PASSWORD_REQUESTS)
    ],
    response: Response,
    user: CurrentUser,
    db: DbSession,
    device: Device,
) -> BaseResponse[SessionResponse]:
    updated, tokens = await user_service.change_password(
        db, user.public_id, request, device
    )
    set_session_cookies(response, tokens, get_jwt_settings())
    session = SessionResponse(user=UserResponse.of(updated), csrf_token=tokens.csrf)
    return BaseResponse.ok(session, "Password changed")

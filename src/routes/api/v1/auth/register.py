from typing import Annotated

from fastapi import APIRouter, Body, Depends

from src.dependencies import DbSession, limit_credentials
from src.schemas.auth.requests import RegisterRequest
from src.schemas.auth.requests_examples import REGISTER_USER_REQUESTS
from src.schemas.auth.responses_examples import REGISTER_USER_EXAMPLES
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.users.responses import UserResponse
from src.services.auth import registration_service
from src.utils.errors import EmailTakenError, RateLimitedError

router = APIRouter()

_DESCRIPTION = """
Creates a **regular user**. The role cannot be chosen: admins are created by the
seed command or promoted by another admin.

The email is unique. Registration does not start a session.
"""


@router.post(
    "/register",
    operation_id="registerUser",
    summary="Create an account",
    description=_DESCRIPTION,
    status_code=201,
    response_model=BaseResponse[UserResponse],
    dependencies=[Depends(limit_credentials)],
    responses={
        **success_response(201, REGISTER_USER_EXAMPLES),
        **error_responses(EmailTakenError, RateLimitedError),
    },
)
async def register_user(
    request: Annotated[RegisterRequest, Body(openapi_examples=REGISTER_USER_REQUESTS)],
    db: DbSession,
) -> BaseResponse[UserResponse]:
    user = await registration_service.register_user(db, request)
    return BaseResponse.ok(UserResponse.of(user), "Account created")

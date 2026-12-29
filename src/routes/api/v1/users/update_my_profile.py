from typing import Annotated

from fastapi import APIRouter, Body

from src.dependencies import CurrentUser, DbSession
from src.routes.access import WRITE
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.users.requests import ProfileUpdateRequest
from src.schemas.users.requests_examples import UPDATE_MY_PROFILE_REQUESTS
from src.schemas.users.responses import UserResponse
from src.schemas.users.responses_examples import UPDATE_MY_PROFILE_EXAMPLES
from src.services.users import user_service

router = APIRouter()

_DESCRIPTION = """
Changes only the fields sent. The email cannot be changed, and the password has
its own endpoint.
"""


@router.patch(
    "/me",
    operation_id="updateMyProfile",
    summary="Update my profile",
    description=_DESCRIPTION,
    response_model=BaseResponse[UserResponse],
    responses={
        **success_response(200, UPDATE_MY_PROFILE_EXAMPLES),
        **error_responses(*WRITE),
    },
)
async def update_my_profile(
    request: Annotated[
        ProfileUpdateRequest, Body(openapi_examples=UPDATE_MY_PROFILE_REQUESTS)
    ],
    user: CurrentUser,
    db: DbSession,
) -> BaseResponse[UserResponse]:
    updated = await user_service.update_profile(db, user, request)
    return BaseResponse.ok(UserResponse.of(updated), "Profile updated")

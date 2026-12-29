from fastapi import APIRouter

from src.dependencies import CurrentUser
from src.routes.access import READ
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.users.responses import UserResponse
from src.schemas.users.responses_examples import GET_MY_PROFILE_EXAMPLES

router = APIRouter()

_DESCRIPTION = """
Returns the profile and role of the authenticated user.
"""


@router.get(
    "/me",
    operation_id="getMyProfile",
    summary="Get my profile",
    description=_DESCRIPTION,
    response_model=BaseResponse[UserResponse],
    responses={
        **success_response(200, GET_MY_PROFILE_EXAMPLES),
        **error_responses(*READ),
    },
)
async def get_my_profile(user: CurrentUser) -> BaseResponse[UserResponse]:
    return BaseResponse.ok(UserResponse.of(user), "Profile retrieved")

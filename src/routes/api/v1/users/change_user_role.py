from typing import Annotated

from fastapi import APIRouter, Body

from src.dependencies import AdminUser, DbSession
from src.routes.access import ADMIN_WRITE
from src.routes.parameters import UserId
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.users.requests import RoleUpdateRequest
from src.schemas.users.requests_examples import CHANGE_USER_ROLE_REQUESTS
from src.schemas.users.responses import UserResponse
from src.schemas.users.responses_examples import CHANGE_USER_ROLE_EXAMPLES
from src.services.users import user_service
from src.utils.errors import OwnRoleChangeError, UserNotFoundError

router = APIRouter()

_DESCRIPTION = """
Promotes a user to admin or returns an admin to regular user. It applies to the
user's next request. Nobody can change their own role, so an admin always remains.
"""


@router.patch(
    "/{user_id}/role",
    operation_id="changeUserRole",
    summary="Change a user's role (admin)",
    description=_DESCRIPTION,
    response_model=BaseResponse[UserResponse],
    responses={
        **success_response(200, CHANGE_USER_ROLE_EXAMPLES),
        **error_responses(*ADMIN_WRITE, UserNotFoundError, OwnRoleChangeError),
    },
)
async def change_user_role(
    user_id: UserId,
    request: Annotated[
        RoleUpdateRequest, Body(openapi_examples=CHANGE_USER_ROLE_REQUESTS)
    ],
    admin: AdminUser,
    db: DbSession,
) -> BaseResponse[UserResponse]:
    user = await user_service.change_role(
        db, admin.public_id, str(user_id), request.role
    )
    return BaseResponse.ok(UserResponse.of(user), "Role updated")

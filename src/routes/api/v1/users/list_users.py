from typing import Annotated

from fastapi import APIRouter, Query

from src.dependencies import AdminUser, DbSession
from src.routes.access import ADMIN_READ
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.common.pagination import Page
from src.schemas.users.requests import UserFilters
from src.schemas.users.responses import UserResponse
from src.schemas.users.responses_examples import LIST_USERS_EXAMPLES
from src.services.users import user_service

router = APIRouter()

_DESCRIPTION = """
Pages through the users, optionally by role or by part of the name or email.
"""


@router.get(
    "",
    operation_id="listUsers",
    summary="List users (admin)",
    description=_DESCRIPTION,
    response_model=BaseResponse[Page[UserResponse]],
    responses={
        **success_response(200, LIST_USERS_EXAMPLES),
        **error_responses(*ADMIN_READ),
    },
)
async def list_users(
    filters: Annotated[UserFilters, Query()], _: AdminUser, db: DbSession
) -> BaseResponse[Page[UserResponse]]:
    rows, total = await user_service.search_users(
        db, filters, filters.search, filters.role
    )
    page = Page.build([UserResponse.of(row) for row in rows], total, filters)
    return BaseResponse.ok(page, "Users retrieved")

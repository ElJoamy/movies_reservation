from fastapi import APIRouter

from src.dependencies import CurrentUser, DbSession
from src.routes.access import WRITE
from src.schemas.common.api_responses import error_responses
from src.services.users import user_service

router = APIRouter()

_DESCRIPTION = """
Removes the photo. It also succeeds when there was none.
"""


@router.delete(
    "/me/photo",
    operation_id="deleteMyPhoto",
    summary="Delete my profile photo",
    description=_DESCRIPTION,
    status_code=204,
    responses=error_responses(*WRITE),
)
async def delete_my_photo(user: CurrentUser, db: DbSession) -> None:
    await user_service.delete_photo(db, user)

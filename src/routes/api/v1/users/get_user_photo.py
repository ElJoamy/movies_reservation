from fastapi import APIRouter
from fastapi.responses import FileResponse

from src.dependencies import CurrentUser, DbSession
from src.routes.access import READ
from src.routes.parameters import UserId
from src.schemas.common.api_responses import error_responses
from src.services.users import user_service
from src.utils.errors import PhotoNotFoundError
from src.utils.photos import PHOTO_MEDIA_TYPE

router = APIRouter()

_DESCRIPTION = """
Returns the image. Users can read their own photo and admins any of them; other
photos answer `404`.
"""
_IMAGE = {"schema": {"type": "string", "format": "binary"}}


@router.get(
    "/{user_id}/photo",
    operation_id="getUserPhoto",
    summary="Get a profile photo",
    description=_DESCRIPTION,
    response_class=FileResponse,
    responses={
        200: {
            "description": "Image content",
            "content": {PHOTO_MEDIA_TYPE: _IMAGE},
        },
        **error_responses(*READ, PhotoNotFoundError),
    },
)
async def get_user_photo(
    user_id: UserId, user: CurrentUser, db: DbSession
) -> FileResponse:
    path = await user_service.get_photo_path(db, user, str(user_id))
    return FileResponse(
        path,
        media_type=PHOTO_MEDIA_TYPE,
        headers={"Cache-Control": "private, no-cache"},
    )

from typing import Annotated

from fastapi import APIRouter, File, UploadFile

from src.config.settings import get_app_settings
from src.dependencies import CurrentUser, DbSession
from src.routes.access import WRITE
from src.schemas.common.api_responses import error_responses, success_response
from src.schemas.common.base_response import BaseResponse
from src.schemas.users.responses import UserResponse
from src.schemas.users.responses_examples import SET_MY_PHOTO_EXAMPLES
from src.services.users import user_service
from src.utils.errors import InvalidPhotoError, PhotoTooLargeError

router = APIRouter()

_MAX_BYTES = get_app_settings().max_photo_bytes
_DESCRIPTION = f"""
Accepts a JPEG, PNG or WebP image of up to {_MAX_BYTES:,} bytes. It is cropped to
512x512, converted to WebP and stripped of metadata such as the GPS location. Its name
and declared type are ignored.
"""

Photo = Annotated[UploadFile, File(description="JPEG, PNG or WebP image")]


@router.put(
    "/me/photo",
    operation_id="setMyPhoto",
    summary="Set my profile photo",
    description=_DESCRIPTION,
    response_model=BaseResponse[UserResponse],
    responses={
        **success_response(200, SET_MY_PHOTO_EXAMPLES),
        **error_responses(*WRITE, InvalidPhotoError, PhotoTooLargeError),
    },
)
async def set_my_photo(
    photo: Photo, user: CurrentUser, db: DbSession
) -> BaseResponse[UserResponse]:
    # One byte over the limit is enough to know that the file is too large.
    content = await photo.read(_MAX_BYTES + 1)
    updated = await user_service.set_photo(db, user, content)
    return BaseResponse.ok(UserResponse.of(updated), "Photo updated")

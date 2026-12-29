from fastapi import APIRouter

from src.routes.api.v1.users import (
    change_my_password,
    change_user_role,
    delete_my_photo,
    get_my_profile,
    get_user_photo,
    list_users,
    set_my_photo,
    update_my_profile,
)

_PREFIX = "/users"

router = APIRouter()
router.include_router(list_users.router, prefix=_PREFIX)
router.include_router(get_my_profile.router, prefix=_PREFIX)
router.include_router(update_my_profile.router, prefix=_PREFIX)
router.include_router(delete_my_photo.router, prefix=_PREFIX)
router.include_router(set_my_photo.router, prefix=_PREFIX)
router.include_router(change_my_password.router, prefix=_PREFIX)
router.include_router(get_user_photo.router, prefix=_PREFIX)
router.include_router(change_user_role.router, prefix=_PREFIX)

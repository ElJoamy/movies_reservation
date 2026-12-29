from fastapi import APIRouter

from src.routes.api.v1.genres import (
    create_genre,
    delete_genre,
    list_genres,
    rename_genre,
)

_PREFIX = "/genres"

router = APIRouter()
router.include_router(create_genre.router, prefix=_PREFIX)
router.include_router(delete_genre.router, prefix=_PREFIX)
router.include_router(list_genres.router, prefix=_PREFIX)
router.include_router(rename_genre.router, prefix=_PREFIX)

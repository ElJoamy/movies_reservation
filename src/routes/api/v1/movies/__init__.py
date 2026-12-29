from fastapi import APIRouter

from src.routes.api.v1.movies import (
    create_movie,
    delete_movie,
    get_movie,
    list_movies,
    update_movie,
)

_PREFIX = "/movies"

router = APIRouter()
router.include_router(create_movie.router, prefix=_PREFIX)
router.include_router(delete_movie.router, prefix=_PREFIX)
router.include_router(get_movie.router, prefix=_PREFIX)
router.include_router(list_movies.router, prefix=_PREFIX)
router.include_router(update_movie.router, prefix=_PREFIX)

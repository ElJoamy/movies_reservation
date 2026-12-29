from fastapi import APIRouter

from src.routes.api.v1 import (
    auditoriums,
    auth,
    genres,
    movies,
    reports,
    reservations,
    sessions,
    showtimes,
    users,
)

router = APIRouter()
router.include_router(auth.router, tags=["auth"])
router.include_router(sessions.router, tags=["sessions"])
router.include_router(users.router, tags=["users"])
router.include_router(genres.router, tags=["genres"])
router.include_router(movies.router, tags=["movies"])
router.include_router(auditoriums.router, tags=["auditoriums"])
router.include_router(showtimes.router, tags=["showtimes"])
router.include_router(reservations.router, tags=["reservations"])
router.include_router(reports.router, tags=["reports"])

from fastapi import APIRouter

from src.routes.api.v1.showtimes import (
    cancel_showtime,
    create_showtime,
    delete_showtime,
    get_billboard,
    get_seat_map,
    get_showtime,
    list_showtimes,
    update_showtime,
)

router = APIRouter()
router.include_router(get_billboard.router)
router.include_router(cancel_showtime.router)
router.include_router(create_showtime.router)
router.include_router(delete_showtime.router)
router.include_router(get_showtime.router)
router.include_router(list_showtimes.router)
router.include_router(get_seat_map.router)
router.include_router(update_showtime.router)

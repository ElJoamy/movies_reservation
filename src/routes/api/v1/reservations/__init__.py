from fastapi import APIRouter

from src.routes.api.v1.reservations import (
    cancel_reservation,
    create_reservation,
    get_reservation,
    list_all_reservations,
    list_my_reservations,
)

router = APIRouter()
router.include_router(list_all_reservations.router)
router.include_router(cancel_reservation.router)
router.include_router(create_reservation.router)
router.include_router(get_reservation.router)
router.include_router(list_my_reservations.router)

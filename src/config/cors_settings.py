from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware

from src.config.settings import CorsSettings
from src.utils.cookies import CSRF_HEADER


def add_cors(application: FastAPI, settings: CorsSettings) -> None:
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", CSRF_HEADER, "X-Request-ID"],
        expose_headers=["X-Request-ID", "Retry-After"],
    )

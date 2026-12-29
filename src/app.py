from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from src.config.database import close_database
from src.config.settings import (
    AppSettings,
    CorsSettings,
    DatabaseSettings,
    JwtSettings,
    SwaggerSettings,
    TrustedHostSettings,
    get_app_settings,
    get_cors_settings,
    get_database_settings,
    get_jwt_settings,
    get_log_settings,
    get_swagger_settings,
    get_trusted_host_settings,
    validate_runtime_settings,
)
from src.exception_handlers import register_exception_handlers
from src.middlewares import register_middlewares
from src.routes.api.v1 import router as api_v1_router
from src.routes.docs import add_documentation_routes
from src.routes.health import router as health_router
from src.schemas.docs.openapi import DESCRIPTION, TAGS
from src.utils.cookies import API_PATH
from src.utils.logger import setup_logger

logger = setup_logger(__name__, get_log_settings())


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    settings: AppSettings = application.state.settings
    logger.info("Application started: environment=%s", settings.environment)
    _log_documentation(application, settings)
    yield
    await close_database()
    logger.info("Application stopped")


def _log_documentation(application: FastAPI, settings: AppSettings) -> None:
    if not application.state.documentation_paths:
        logger.warning("API documentation disabled: SWAGGER credentials are empty")
        return
    # 0.0.0.0 is a listening address, not one that a browser can open.
    host = "localhost" if settings.host == "0.0.0.0" else settings.host  # noqa: S104
    for label, path in application.state.documentation_paths.items():
        logger.info(
            "API documentation: %s -> http://%s:%d%s", label, host, settings.port, path
        )


def create_app(
    app_settings: AppSettings | None = None,
    database_settings: DatabaseSettings | None = None,
    jwt_settings: JwtSettings | None = None,
    swagger_settings: SwaggerSettings | None = None,
    cors_settings: CorsSettings | None = None,
    trusted_host_settings: TrustedHostSettings | None = None,
) -> FastAPI:
    app_settings = app_settings or get_app_settings()
    swagger_settings = swagger_settings or get_swagger_settings()
    cors_settings = cors_settings or get_cors_settings()
    trusted_host_settings = trusted_host_settings or get_trusted_host_settings()
    validate_runtime_settings(
        app=app_settings,
        database=database_settings or get_database_settings(),
        jwt=jwt_settings or get_jwt_settings(),
        swagger=swagger_settings,
        cors=cors_settings,
        trusted_hosts=trusted_host_settings,
    )
    application = FastAPI(
        title=app_settings.service_name,
        summary=app_settings.service_description,
        description=DESCRIPTION,
        version=app_settings.service_version,
        openapi_tags=TAGS,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    application.state.settings = app_settings
    register_exception_handlers(application)
    application.include_router(health_router)
    application.include_router(api_v1_router, prefix=API_PATH)
    application.state.documentation_paths = add_documentation_routes(
        application, app_settings, swagger_settings
    )
    register_middlewares(
        application,
        app_settings,
        cors_settings,
        swagger_settings,
        trusted_host_settings,
    )
    return application


app = create_app()


def main() -> None:
    settings = get_app_settings()
    uvicorn.run(
        app,
        host=settings.host,
        port=settings.port,
        log_level=get_log_settings().level.value.lower(),
        server_header=False,
        # RequestContextMiddleware logs each request, and register_middlewares
        # applies APP_TRUSTED_PROXIES however the API is started.
        access_log=False,
        proxy_headers=False,
    )


if __name__ == "__main__":
    main()

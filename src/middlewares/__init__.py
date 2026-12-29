from fastapi import FastAPI
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from src.config.cors_settings import add_cors
from src.config.settings import (
    AppSettings,
    CorsSettings,
    SwaggerSettings,
    TrustedHostSettings,
)
from src.middlewares.body_size_limit import BodySizeLimitMiddleware
from src.middlewares.request_context import RequestContextMiddleware
from src.middlewares.security_headers import SecurityHeadersMiddleware
from src.middlewares.unexpected_errors import UnexpectedErrorMiddleware


def register_middlewares(
    application: FastAPI,
    app: AppSettings,
    cors: CorsSettings,
    swagger: SwaggerSettings,
    trusted_hosts: TrustedHostSettings,
) -> None:
    """The last middleware added is the outermost one."""
    application.add_middleware(
        BodySizeLimitMiddleware,
        default_limit=app.max_request_body_bytes,
        photo_limit=app.max_photo_bytes,
    )
    application.add_middleware(UnexpectedErrorMiddleware)
    application.add_middleware(GZipMiddleware, minimum_size=app.gzip_minimum_size)
    application.add_middleware(
        TrustedHostMiddleware, allowed_hosts=trusted_hosts.allowed_hosts
    )
    # Around every error response, so that browsers can read the real status.
    add_cors(application, cors)
    application.add_middleware(
        SecurityHeadersMiddleware, docs_prefix=swagger.docs_prefix, hsts=app.is_deployed
    )
    application.add_middleware(RequestContextMiddleware)
    application.add_middleware(
        ProxyHeadersMiddleware, trusted_hosts=app.trusted_proxies
    )

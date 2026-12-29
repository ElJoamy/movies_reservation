from http import HTTPStatus
from typing import cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from starlette.exceptions import HTTPException

from src.config.settings import get_log_settings
from src.middlewares.body_size_limit import BodyTooLargeError
from src.schemas.common.api_responses import (
    ErrorResponse,
    ValidationErrorResponse,
    ValidationIssue,
)
from src.utils.errors import (
    ApplicationError,
    ConcurrentUpdateError,
    DatabaseUnavailableError,
    driver_code,
)
from src.utils.logger import setup_logger

logger = setup_logger(__name__, get_log_settings())
# Lock wait timeout and deadlock.
_LOCK_ERRORS = {1205, 1213}
# Too many connections, access denied, unknown database and shutdown. The 2000s are
# connection failures. Other codes, such as an unknown column, are bugs.
_UNAVAILABLE_ERRORS = {1040, 1044, 1045, 1049, 1053, 1203, 1226, *range(2000, 2100)}


async def handle_application_error(request: Request, error: Exception) -> JSONResponse:
    error = cast(ApplicationError, error)
    logger.info("Request rejected: %s %s", error.status_code, error.error_code)
    body = ErrorResponse(error=error.error_code, message=error.client_message)
    headers = {"Retry-After": str(error.retry_after)} if error.retry_after else None
    return JSONResponse(
        body.model_dump(), status_code=error.status_code, headers=headers
    )


async def handle_database_error(request: Request, error: Exception) -> JSONResponse:
    """MySQL can choose any transaction as a deadlock victim; retrying is safe."""
    code = driver_code(cast(DBAPIError, error))
    if code in _LOCK_ERRORS:
        return await handle_application_error(request, ConcurrentUpdateError())
    if code in _UNAVAILABLE_ERRORS:
        return await handle_unavailable_database(request, error)
    raise error


async def handle_unavailable_database(
    request: Request, error: Exception
) -> JSONResponse:
    code = driver_code(error) if isinstance(error, DBAPIError) else None
    logger.error("Database unavailable: type=%s code=%s", type(error).__name__, code)
    return await handle_application_error(request, DatabaseUnavailableError())


async def handle_http_error(request: Request, error: Exception) -> JSONResponse:
    error = cast(HTTPException, error)
    if isinstance(error, BodyTooLargeError):
        return await handle_application_error(request, error.reason)
    phrase = HTTPStatus(error.status_code).phrase
    body = ErrorResponse(
        error=phrase.lower().replace(" ", "_"), message=str(error.detail)
    )
    return JSONResponse(
        body.model_dump(), status_code=error.status_code, headers=error.headers
    )


async def handle_validation_error(request: Request, error: Exception) -> JSONResponse:
    error = cast(RequestValidationError, error)
    # The rejected input is left out: it may be a password.
    details = [
        ValidationIssue(
            location=str(issue["loc"][0]),
            field=".".join(str(part) for part in issue["loc"][1:]),
            message=issue["msg"].removeprefix("Value error, "),
        )
        for issue in error.errors()
    ]
    body = ValidationErrorResponse(details=details)
    return JSONResponse(body.model_dump(), status_code=422)


def register_exception_handlers(application: FastAPI) -> None:
    application.add_exception_handler(ApplicationError, handle_application_error)
    application.add_exception_handler(OperationalError, handle_database_error)
    for unavailable in (InterfaceError, PoolTimeoutError):
        application.add_exception_handler(unavailable, handle_unavailable_database)
    application.add_exception_handler(HTTPException, handle_http_error)
    application.add_exception_handler(RequestValidationError, handle_validation_error)

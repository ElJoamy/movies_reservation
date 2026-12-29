import traceback

from sqlalchemy.exc import DBAPIError
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from src.config.settings import get_log_settings
from src.schemas.common.api_responses import ErrorResponse
from src.utils.errors import driver_code
from src.utils.logger import setup_logger

logger = setup_logger(__name__, get_log_settings())


def _log(error: BaseException) -> None:
    cause: BaseException | None = error
    while cause is not None and not isinstance(cause, DBAPIError):
        cause = cause.__cause__ or cause.__context__
    if cause is None:
        logger.error("Unexpected failure", exc_info=error)
        return
    # Driver messages quote values, such as "Duplicate entry 'ana@example.com'".
    logger.error(
        "Unexpected database failure: type=%s code=%s\n%s",
        type(cause).__name__,
        driver_code(cause),
        "".join(traceback.format_tb(error.__traceback__)),
    )


class UnexpectedErrorMiddleware:
    """Logs the failure and hides its details from the client."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def tracking_send(message: Message) -> None:
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception as error:
            _log(error)
            if started:
                # The server closes the connection. It would also log the original
                # error, so it does not receive it.
                raise RuntimeError("The response was interrupted") from None
            body = ErrorResponse(
                error="internal_server_error", message="An unexpected error occurred"
            )
            response = JSONResponse(body.model_dump(), status_code=500)
            await response(scope, receive, send)

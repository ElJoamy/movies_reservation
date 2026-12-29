from fastapi import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from src.utils.cookies import API_PATH
from src.utils.errors import ApplicationError, PayloadTooLargeError, PhotoTooLargeError

_PHOTO_PATH = f"{API_PATH}/users/me/photo"
# Boundaries and headers around the file in a multipart body.
_MULTIPART_OVERHEAD = 16 * 1024


class BodyTooLargeError(HTTPException):
    """FastAPI only lets HTTPException out while it reads the body."""

    def __init__(self, reason: ApplicationError) -> None:
        super().__init__(status_code=reason.status_code)
        self.reason = reason


class BodySizeLimitMiddleware:
    """Counts the bytes received, so a missing Content-Length does not help."""

    def __init__(self, app: ASGIApp, default_limit: int, photo_limit: int) -> None:
        self.app = app
        self.default_limit = default_limit
        self.photo_limit = photo_limit + _MULTIPART_OVERHEAD

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        is_photo = scope["path"] == _PHOTO_PATH
        limit = self.photo_limit if is_photo else self.default_limit
        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > limit:
                raise BodyTooLargeError(
                    PhotoTooLargeError() if is_photo else PayloadTooLargeError()
                )
            return message

        await self.app(scope, limited_receive, send)

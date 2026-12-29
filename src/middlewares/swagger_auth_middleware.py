import base64
import binascii
import secrets

from starlette.responses import Response
from starlette.types import ASGIApp, Receive, Scope, Send

from src.config.settings import get_log_settings
from src.utils.logger import setup_logger

logger = setup_logger(__name__, get_log_settings())


class SwaggerAuthMiddleware:
    """HTTP Basic for the documentation; every other path passes through."""

    def __init__(
        self,
        app: ASGIApp,
        protected_paths: frozenset[str],
        username: str,
        password: str,
    ) -> None:
        self.app = app
        self.protected_paths = protected_paths
        self.username = username.encode()
        self.password = password.encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] not in self.protected_paths:
            await self.app(scope, receive, send)
            return
        username, password = self._read_credentials(scope)
        # Both are always compared, so the time does not say which one is wrong.
        username_matches = secrets.compare_digest(username, self.username)
        password_matches = secrets.compare_digest(password, self.password)
        if username_matches and password_matches:
            await self.app(scope, receive, send)
            return
        logger.warning("Documentation authentication failed: path=%s", scope["path"])
        response = Response(
            status_code=401,
            headers={"WWW-Authenticate": 'Basic realm="API documentation"'},
        )
        await response(scope, receive, send)

    @staticmethod
    def _read_credentials(scope: Scope) -> tuple[bytes, bytes]:
        authorization = dict(scope["headers"]).get(b"authorization", b"")
        scheme, _, encoded = authorization.partition(b" ")
        if scheme.lower() != b"basic":
            return b"", b""
        try:
            decoded = base64.b64decode(encoded, validate=True)
        except binascii.Error:
            return b"", b""
        username, _, password = decoded.partition(b":")
        return username, password

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), geolocation=(), microphone=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}
_HSTS = "max-age=63072000; includeSubDomains"
_API_CSP = "default-src 'none'; frame-ancestors 'none'"
# The viewers load pinned bundles from jsDelivr.
_DOCS_CSP = (
    "default-src 'none'; connect-src 'self'; "
    "img-src 'self' data: blob: https://fastapi.tiangolo.com https://cdn.redoc.ly; "
    "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "font-src 'self' data: https://cdn.jsdelivr.net; worker-src blob:; "
    "frame-ancestors 'none'"
)
# Only the Arazzo viewer compiles WebAssembly. It does not enable JavaScript eval.
_WORKFLOWS_CSP = _DOCS_CSP.replace(
    "script-src 'self'", "script-src 'self' 'wasm-unsafe-eval'"
)


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp, docs_prefix: str, hsts: bool) -> None:
        self.app = app
        self.hsts = hsts
        self.docs_prefix = docs_prefix

    def _policy(self, path: str) -> str:
        if path == f"{self.docs_prefix}/workflows":
            return _WORKFLOWS_CSP
        if path == self.docs_prefix or path.startswith(f"{self.docs_prefix}/"):
            return _DOCS_CSP
        return _API_CSP

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        policy = self._policy(scope["path"])

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in _HEADERS.items():
                    headers.setdefault(name, value)
                headers["Content-Security-Policy"] = policy
                if self.hsts:
                    headers["Strict-Transport-Security"] = _HSTS
            await send(message)

        await self.app(scope, receive, send_with_headers)

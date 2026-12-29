"""Documentation pages, documents and their routes."""

import json
from collections.abc import Awaitable, Callable
from html import escape

from fastapi import APIRouter, FastAPI
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse

from src.config.settings import AppSettings, DocsExtraUi, SwaggerSettings
from src.middlewares.swagger_auth_middleware import SwaggerAuthMiddleware
from src.schemas.docs.arazzo import ARAZZO_MEDIA_TYPE, build_arazzo_document
from src.schemas.docs.openapi import build_openapi
from src.utils.cookies import CSRF_COOKIE, CSRF_HEADER

PageRenderer = Callable[[str, str], HTMLResponse]

_CDN = "https://cdn.jsdelivr.net/npm"
# Exact versions with Subresource Integrity; change both together.
_SCALAR = (
    f"{_CDN}/@scalar/api-reference@1.89.0/dist/browser/standalone.js",
    "sha384-xe2T/vWpnA8/GyHv6E94/qAF/Ajwj9UzVI2Q5fRon0voFzu5RRIIc+3+XDsFp5zB",
)
_RAPIDOC = (
    f"{_CDN}/rapidoc@15.3.0/dist/rapidoc-min.js",
    "sha384-umu5p/DCveY3zFxdzBU4sOCAU27Q854c3McVQT7h+L16//789Ko5Iygss7IvVfcc",
)
_ARAZZO_JS = (
    f"{_CDN}/@jentic/arazzo-ui@1.0.0-alpha.37/dist/arazzo-ui.js",
    "sha384-FIeI0kZZGh9p50SRpLwhGgcwBFctn1Q4QX3MX5WGXKN0xxVmiJJnd/yFNKapPux4",
)
_ARAZZO_CSS = (
    f"{_CDN}/@jentic/arazzo-ui@1.0.0-alpha.37/dist/arazzo-ui.css",
    "sha384-lU+ZzIWixqXleNgY1hokwe+flUjcXyZcS4tWkkDxWy94cX7GrMaVlSBz/qm+8OGL",
)

# Every viewer that sends requests returns the CSRF cookie in its header.
_CSRF_FUNCTION = f"""
function csrfFor(method) {{
  if (['GET', 'HEAD'].includes((method || 'GET').toUpperCase())) return null;
  const pair = document.cookie.split('; ').find(c => c.startsWith('{CSRF_COOKIE}='));
  return pair ? decodeURIComponent(pair.slice(pair.indexOf('=') + 1)) : null;
}}
"""
# Swagger UI only accepts functions in its script, not in JSON parameters.
_SWAGGER_INTERCEPTOR = f"""
requestInterceptor: (request) => {{
  const csrf = csrfFor(request.method);
  if (csrf) request.headers['{CSRF_HEADER}'] = csrf;
  return request;
}},
"""


def _script(source: tuple[str, str], *, module: bool = False) -> str:
    url, integrity = source
    kind = ' type="module"' if module else ""
    return (
        f'<script{kind} src="{url}" integrity="{integrity}" '
        'crossorigin="anonymous"></script>'
    )


def _json(value: object) -> str:
    # `<` is escaped so that the value cannot close the inline script.
    return json.dumps(value).replace("<", "\\u003c")


def _page(title: str, body: str) -> HTMLResponse:
    return HTMLResponse(
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{escape(title)}</title></head><body>{body}</body></html>"
    )


def index_html(title: str, pages: dict[str, tuple[str, str]]) -> HTMLResponse:
    """List of links; `pages` maps each name to its path and description."""
    items = "".join(
        f'<li><a href="{escape(path)}">{escape(name)}</a><p>{escape(text)}</p></li>'
        for name, (path, text) in pages.items()
    )
    style = (
        ":root{color-scheme:light dark}"
        "body{font:16px/1.5 system-ui,sans-serif;max-width:40rem;margin:3rem auto;"
        "padding:0 1rem}ul{list-style:none;padding:0}"
        "li{margin:1.25rem 0}a{font-weight:600}p{margin:.15rem 0}"
    )
    heading = escape(title)
    return _page(title, f"<style>{style}</style><h1>{heading}</h1><ul>{items}</ul>")


def swagger_html(openapi_url: str, title: str) -> HTMLResponse:
    page = get_swagger_ui_html(
        openapi_url=openapi_url,
        title=title,
        swagger_ui_parameters={"displayRequestDuration": True, "filter": True},
    )
    marker = "SwaggerUIBundle({"
    start = "const ui = "
    html = bytes(page.body).decode()
    html = html.replace(marker, marker + _SWAGGER_INTERCEPTOR, 1)
    return HTMLResponse(html.replace(start, _CSRF_FUNCTION + start, 1))


def redoc_html(openapi_url: str, title: str) -> HTMLResponse:
    return get_redoc_html(openapi_url=openapi_url, title=title, with_google_fonts=False)


def scalar_html(openapi_url: str, title: str) -> HTMLResponse:
    config = _json(
        {
            "url": openapi_url,
            "agent": {"disabled": True},
            "hideClientButton": True,
            "hideOpenInAiLinks": True,
            "persistAuth": False,
            "showDeveloperTools": "never",
            "telemetry": False,
            "withDefaultFonts": False,
        }
    )
    # Not `onBeforeRequest`: its header is replaced by the empty field of the form.
    script = f"""{_CSRF_FUNCTION}
    Scalar.createApiReference('#app', {{...{config},
      onRequestBuilt: ({{request}}) => {{
        const csrf = csrfFor(request.method);
        if (csrf) request.headers.set('{CSRF_HEADER}', csrf);
      }}}});
    """
    return _page(
        title, f'<div id="app"></div>{_script(_SCALAR)}<script>{script}</script>'
    )


def rapidoc_html(openapi_url: str, title: str) -> HTMLResponse:
    script = f"""{_CSRF_FUNCTION}
    document.querySelector('rapi-doc').addEventListener('before-try', event => {{
      const csrf = csrfFor(event.detail.request.method);
      if (csrf) event.detail.request.headers.set('{CSRF_HEADER}', csrf);
    }});
    """
    return _page(
        title,
        f"{_script(_RAPIDOC, module=True)}"
        f'<rapi-doc spec-url="{escape(openapi_url)}" render-style="read" '
        'allow-spec-url-load="false" allow-spec-file-load="false" '
        'show-header="false" load-fonts="false" fetch-credentials="same-origin">'
        f"</rapi-doc><script>{script}</script>",
    )


def workflows_html(arazzo_url: str, title: str) -> HTMLResponse:
    css, integrity = _ARAZZO_CSS
    # Mounting again is the only way to change the view. The first mount can also run
    # before the viewer's parser is ready (error 9000001), so it is repeated once.
    script = f"""
    const root = document.getElementById('root'), key = 'arazzo-view';
    const buttons = [...document.querySelectorAll('#views button')];
    let ui, text;
    function show(view) {{
      if (ui) ui.unmount();
      ui = ArazzoUI({{dom_id: '#root', document: text, view}});
      localStorage.setItem(key, view);
      buttons.forEach(b => b.setAttribute('aria-pressed', b.dataset.view === view));
    }}
    fetch({_json(arazzo_url)}, {{credentials: 'same-origin'}})
      .then(response => response.text())
      .then(body => {{
        text = body;
        buttons.forEach(b => b.addEventListener('click', () => show(b.dataset.view)));
        const saved = localStorage.getItem(key);
        const known = buttons.some(b => b.dataset.view === saved);
        show(known ? saved : 'split');
        let checks = 20;
        const timer = setInterval(() => {{
          const failed = root.innerText.includes('9000001');
          if (failed) show(localStorage.getItem(key));
          if (failed || --checks <= 0) clearInterval(timer);
        }}, 500);
      }});
    """
    views = "".join(
        f'<button type="button" data-view="{view}">{view.title()}</button>'
        for view in ("docs", "split", "diagram")
    )
    return _page(
        title,
        f'<link rel="stylesheet" href="{css}" integrity="{integrity}" '
        f'crossorigin="anonymous"><style>{_ARAZZO_THEME}</style>'
        f'<header id="views"><span>{escape(title)}</span><nav>{views}</nav></header>'
        f'<div id="root"></div>{_script(_ARAZZO_JS)}<script>{script}</script>',
    )


# Dark palette close to Scalar's. The Mermaid tabs keep the colors of the package.
_ARAZZO_THEME = """
html,body{margin:0;background:#0f0f10}
.arazzo-ui{
--arazzo-bg:#0f0f10;--arazzo-bg-secondary:#161618;--arazzo-card:#1b1b1e;
--arazzo-card-selected:#1d2633;--arazzo-border:#2b2b30;--arazzo-border-hover:#3f5d84;
--arazzo-input-border:#4a4a52;--arazzo-fg:#e6e6e9;--arazzo-fg-lighter:#c3c3c9;
--arazzo-muted-fg:#9a9aa3;--arazzo-subtle-fg:#7b7b84;--arazzo-expression-fg:#9cc4ff;
--arazzo-primary:#3b82f6;--arazzo-primary-hover:#60a5fa;--arazzo-primary-fg:#ffffff;
--arazzo-primary-bg:rgb(59 130 246 / .12);--arazzo-ring:#3b82f6;
--arazzo-ring-glow:rgb(59 130 246 / .3);--arazzo-selected-bg:#1d2633;
--arazzo-selected-border:#3f5d84;--arazzo-on-accent:#ffffff;
--arazzo-primary-50:#1d2633;--arazzo-primary-100:#1d2633;--arazzo-primary-300:#60a5fa;
--arazzo-primary-500:#3b82f6;--arazzo-primary-700:#2b3f5c;--arazzo-primary-850:#161618;
--arazzo-primary-900:#1b1b1e;--arazzo-primary-950:#0f0f10;
--arazzo-accent-green:#3fb98a;--arazzo-accent-blue:#60a5fa;
--arazzo-success:#3fb98a;--arazzo-success-hover:#5ccf9f;
--arazzo-success-bg:rgb(63 185 138 / .12);--arazzo-success-border:rgb(63 185 138 / .35);
--arazzo-warning:#f0b35a;--arazzo-warning-bg:rgb(240 179 90 / .12);
--arazzo-danger:#f87171;--arazzo-danger-bg:rgb(248 113 113 / .12);
--arazzo-info:#60a5fa;--arazzo-info-bg:rgb(96 165 250 / .12);
--arazzo-badge-get-fg:#60a5fa;--arazzo-badge-get-bg:rgb(96 165 250 / .14);
--arazzo-badge-post-fg:#3fb98a;--arazzo-badge-post-bg:rgb(63 185 138 / .14);
--arazzo-badge-other-fg:#c3c3c9;--arazzo-badge-other-bg:#26262b;
--arazzo-highlight-info-bg:#1d2633;--arazzo-overlay:rgb(0 0 0 / .6);
--arazzo-shadow:0 1px 2px 0 rgb(0 0 0 / .4);
--arazzo-font-sans:system-ui,-apple-system,"Segoe UI",sans-serif;
--arazzo-font-heading:system-ui,-apple-system,"Segoe UI",sans-serif;
--arazzo-font-mono:ui-monospace,SFMono-Regular,Menlo,monospace;
color-scheme:dark}
.arazzo-ui .react-flow{--xy-background-color:#0f0f10;--xy-edge-stroke:#4a4a52;
--xy-controls-button-background-color:#1b1b1e;--xy-controls-button-color:#e6e6e9}
.arazzo-ui:has(> div > .arazzo-diagram-view){flex-direction:row-reverse}
.arazzo-ui .start-node{background:var(--arazzo-primary)!important;
border-color:var(--arazzo-primary)!important}
#views{height:48px;box-sizing:border-box;display:flex;align-items:center;
justify-content:space-between;padding:0 16px;background:#161618;
border-bottom:1px solid #2b2b30;color:#e6e6e9;
font:600 14px system-ui,-apple-system,"Segoe UI",sans-serif}
#views nav{display:flex;border:1px solid #2b2b30;border-radius:6px;overflow:hidden}
#views button{background:#1b1b1e;color:#c3c3c9;border:0;padding:6px 14px;
font:inherit;font-weight:500;cursor:pointer}
#views button+button{border-left:1px solid #2b2b30}
#views button:hover{background:#26262b}
#views button[aria-pressed=true]{background:#3b82f6;color:#fff}
#root{height:calc(100vh - 48px)}
"""


_EXTRA_PAGES: dict[DocsExtraUi, tuple[str, str, PageRenderer]] = {
    DocsExtraUi.SCALAR: ("Scalar", "Modern reference with search", scalar_html),
    DocsExtraUi.RAPIDOC: ("RapiDoc", "Everything in one page", rapidoc_html),
    DocsExtraUi.WORKFLOWS: (
        "Workflows",
        "Use cases from beginning to end, with diagrams",
        workflows_html,
    ),
}


def _endpoint(
    render: PageRenderer, contract_url: str, title: str
) -> Callable[[], Awaitable[HTMLResponse]]:
    async def endpoint() -> HTMLResponse:
        return render(contract_url, title)

    return endpoint


def add_documentation_routes(
    application: FastAPI, app_settings: AppSettings, settings: SwaggerSettings
) -> dict[str, str]:
    """Return the path of each page; empty when the documentation is disabled."""
    credentials = settings.credentials
    if credentials is None:
        return {}
    prefix, title = settings.docs_prefix, application.title
    openapi_url, arazzo_url = f"{prefix}/openapi.json", f"{prefix}/arazzo.json"

    router = APIRouter(prefix=prefix, include_in_schema=False)
    pages: dict[str, tuple[str, str]] = {}

    def add_page(
        name: str, label: str, description: str, render: PageRenderer, contract_url: str
    ) -> None:
        pages[label] = (f"{prefix}/{name}", description)
        router.add_api_route(
            f"/{name}", _endpoint(render, contract_url, f"{title} - {label}")
        )

    add_page("docs", "Swagger UI", "Try the endpoints", swagger_html, openapi_url)
    add_page("redoc", "ReDoc", "Reference in three columns", redoc_html, openapi_url)
    for ui in settings.enabled_extra_uis(app_settings.environment):
        contract_url = arazzo_url if ui is DocsExtraUi.WORKFLOWS else openapi_url
        add_page(ui.value, *_EXTRA_PAGES[ui], contract_url)
    pages["OpenAPI JSON"] = (openapi_url, "Contract for code generators")
    pages["Arazzo JSON"] = (arazzo_url, "Workflows for tools and agents")

    @router.get("")
    async def index() -> HTMLResponse:
        return index_html(title, pages)

    @router.get("/openapi.json")
    async def openapi_json() -> JSONResponse:
        return JSONResponse(build_openapi(application))

    @router.get("/arazzo.json")
    async def arazzo_json() -> JSONResponse:
        return JSONResponse(
            build_arazzo_document(title, application.version),
            media_type=ARAZZO_MEDIA_TYPE,
        )

    application.include_router(router)
    paths = {label: path for label, (path, _) in pages.items()}
    username, password = credentials
    application.add_middleware(
        SwaggerAuthMiddleware,
        protected_paths=frozenset({prefix, *paths.values()}),
        username=username,
        password=password,
    )
    return paths

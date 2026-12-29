from collections.abc import Callable
from typing import Any

from src.schemas.docs.arazzo import administration, booking, session

ARAZZO_VERSION = "1.0.1"
ARAZZO_MEDIA_TYPE = "application/vnd.oai.workflows+json"

FEATURES: tuple[Callable[[], list[dict[str, Any]]], ...] = (
    session.workflows,
    booking.workflows,
    administration.workflows,
)


def build_arazzo_document(api_title: str, api_version: str) -> dict[str, Any]:
    return {
        "arazzo": ARAZZO_VERSION,
        "info": {
            "title": f"{api_title} workflows",
            "summary": "Multi-step use of the API",
            "description": (
                "How to chain the endpoints. `login` sets cookies that the client "
                "must keep. Every later write also needs the `X-CSRF-Token` header "
                "declared in the OpenAPI security schemes, with the `csrfToken` "
                "output of the login step."
            ),
            "version": api_version,
        },
        # Relative to this document, so it follows the documentation prefix.
        "sourceDescriptions": [
            {"name": "moviesReservationApi", "url": "./openapi.json", "type": "openapi"}
        ],
        "workflows": [workflow for build in FEATURES for workflow in build()],
    }

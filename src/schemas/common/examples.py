"""Builders of OpenAPI examples. A test validates them against the schemas."""

from typing import Any

from fastapi.openapi.models import Example

Examples = dict[str, dict[str, Any]]

# FastAPI removes every null of the examples; `build_openapi` puts these back.
NULL = "\x00null"


def keep_nulls(value: Any) -> Any:
    if isinstance(value, dict):
        return {name: keep_nulls(item) for name, item in value.items()}
    if isinstance(value, list):
        return [keep_nulls(item) for item in value]
    return NULL if value is None else value


def request_example(summary: str, value: dict[str, Any]) -> Example:
    return {"summary": summary, "value": keep_nulls(value)}


def example(summary: str, message: str, data: Any) -> dict[str, Any]:
    value = {"success": True, "data": data, "message": message, "error": None}
    return {"summary": summary, "value": keep_nulls(value)}


def page(items: list[Any], *, total: int | None = None, size: int = 20) -> Any:
    total = len(items) if total is None else total
    return {
        "items": items,
        "meta": {
            "page": 1,
            "page_size": size,
            "total_items": total,
            "total_pages": -(-total // size),
        },
    }


def listing(message: str, items: list[Any], total: int, empty: str) -> Examples:
    """The three situations that a client of a paginated list must handle."""
    return {
        "results": example("Everything fits in one page", message, page(items)),
        "more_pages": example(
            "First page of several", message, page(items, total=total, size=len(items))
        ),
        "empty": example(empty, message, page([])),
    }

"""Error bodies and the OpenAPI documentation of every response."""

from collections import defaultdict
from typing import Any, Literal

from pydantic import BaseModel, Field

from src.schemas.common.examples import Examples, keep_nulls
from src.utils.errors import ApplicationError


class ErrorResponse(BaseModel):
    success: Literal[False] = Field(default=False, description="Always false on errors")
    data: None = Field(default=None, description="Always null on errors")
    message: str = Field(description="Client-facing explanation")
    error: str = Field(description="Stable machine-readable code")


class ValidationIssue(BaseModel):
    location: str = Field(
        description="Part of the request that failed: body, query, path or header"
    )
    field: str = Field(description="Dotted path of the invalid field")
    message: str = Field(description="Reason it was rejected")


class ValidationErrorResponse(ErrorResponse):
    message: str = Field(default="The request is not valid", description="Explanation")
    error: str = Field(default="validation_error", description="Stable code")
    details: list[ValidationIssue] = Field(
        default_factory=list, description="One entry per invalid field"
    )


def success_response(
    status_code: int, examples: Examples
) -> dict[int | str, dict[str, Any]]:
    return {
        status_code: {
            "description": " / ".join(item["summary"] for item in examples.values()),
            "content": {"application/json": {"examples": examples}},
        }
    }


def error_responses(*types: type[ApplicationError]) -> dict[int | str, dict[str, Any]]:
    """OpenAPI responses built from the errors themselves, so they cannot drift."""
    grouped: dict[int, list[type[ApplicationError]]] = defaultdict(list)
    for error in types:
        grouped[error.status_code].append(error)
    retry_after = {
        "Retry-After": {
            "description": "Seconds to wait before repeating the request",
            "schema": {"type": "integer"},
        }
    }
    return {
        status: {
            "model": ErrorResponse,
            "description": "; ".join(item.client_message for item in items),
            "content": {
                "application/json": {
                    "examples": {
                        item.error_code: {
                            "summary": item.client_message,
                            "value": keep_nulls(
                                ErrorResponse(
                                    error=item.error_code, message=item.client_message
                                ).model_dump()
                            ),
                        }
                        for item in items
                    }
                }
            },
        }
        | ({"headers": retry_after} if status == 429 else {})
        for status, items in grouped.items()
    }

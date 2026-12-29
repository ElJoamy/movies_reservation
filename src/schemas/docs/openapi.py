"""OpenAPI metadata and the details FastAPI cannot infer."""

from typing import Any

from fastapi import FastAPI

from src.schemas.common.api_responses import ValidationErrorResponse, ValidationIssue
from src.schemas.common.examples import NULL
from src.utils.cookies import CSRF_HEADER

DESCRIPTION = """
Movie catalog, showtime scheduling, seat reservations and reports.

## Try it here

1. Run `POST /api/v1/auth/login`. The browser keeps the session cookies.
2. Call any other endpoint. Swagger UI, Scalar and RapiDoc add the `X-CSRF-Token`
   header to write requests; other clients take it from the login response.

## Conventions

- Successful responses use `{success, data, message, error}`; deletions return `204`.
- Errors use the same envelope with a stable `error` code. Validation errors (`422`)
  add `details` with the location of each problem.
- Instants are UTC in responses and need an offset in requests. Days (`date`) belong
  to the cinema timezone.
- Amounts are decimal strings, such as `"45.00"`.
- Lists use `page` and `page_size`, and return `meta` with the totals.
- Every response has an `X-Request-ID` header that also appears in the logs.
"""

TAGS = [
    {"name": "auth", "description": "Registration and session lifecycle"},
    {"name": "sessions", "description": "Devices where my account is open"},
    {"name": "users", "description": "Own profile, and user management for admins"},
    {"name": "genres", "description": "Movie genres"},
    {"name": "movies", "description": "Movie catalog"},
    {"name": "auditoriums", "description": "Rooms and seat layouts, for admins"},
    {"name": "showtimes", "description": "Billboard, schedule and seat maps"},
    {"name": "reservations", "description": "Seat reservations"},
    {"name": "reports", "description": "Occupancy and revenue, for admins"},
    {"name": "health", "description": "Probes for the orchestrator"},
]

_WRITE_METHODS = {"post", "put", "patch", "delete"}
_REPLACED_SCHEMAS = ("HTTPValidationError", "ValidationError")


def build_openapi(application: FastAPI) -> dict[str, Any]:
    if application.openapi_schema is None:
        application.openapi_schema = _restore_nulls(_customize(application.openapi()))
    return application.openapi_schema


def _restore_nulls(value: Any) -> Any:
    if isinstance(value, dict):
        return {name: _restore_nulls(item) for name, item in value.items()}
    if isinstance(value, list):
        return [_restore_nulls(item) for item in value]
    return None if value == NULL else value


def _customize(schema: dict[str, Any]) -> dict[str, Any]:
    components = schema["components"]
    components["securitySchemes"]["csrfToken"] = {
        "type": "apiKey",
        "in": "header",
        "name": CSRF_HEADER,
        "description": "`csrf_token` from the login response, for write requests",
    }
    validation = ValidationErrorResponse.model_json_schema(
        ref_template="#/components/schemas/{model}"
    )
    components["schemas"].update(validation.pop("$defs"))
    components["schemas"]["ValidationErrorResponse"] = validation
    for name in _REPLACED_SCHEMAS:
        components["schemas"].pop(name, None)

    for methods in schema["paths"].values():
        for method, operation in methods.items():
            if method in _WRITE_METHODS:
                # In one object, both requirements apply together.
                for requirement in operation.get("security", []):
                    requirement["csrfToken"] = []
            _document_validation(operation, components["schemas"])
    return schema


def _variants(schema: dict[str, Any], schemas: dict[str, Any]) -> list[dict[str, Any]]:
    """Flatten `$ref` and `anyOf` into the schemas they stand for."""
    if "$ref" in schema:
        return _variants(schemas[schema["$ref"].rpartition("/")[2]], schemas)
    if "anyOf" in schema:
        return [item for part in schema["anyOf"] for item in _variants(part, schemas)]
    return [schema]


def _validation_example(summary: str, issues: list[ValidationIssue]) -> dict[str, Any]:
    body = ValidationErrorResponse(details=issues)
    return {"summary": summary, "value": body.model_dump()}


def _validation_examples(
    operation: dict[str, Any], schemas: dict[str, Any]
) -> dict[str, Any]:
    """Only mistakes that this endpoint, and not another, can receive."""
    examples = {}
    for media_type, media in (
        operation.get("requestBody", {}).get("content", {}).items()
    ):
        (body,) = _variants(media["schema"], schemas)
        if missing := body.get("required", []):
            examples["missing_fields"] = _validation_example(
                "Missing fields",
                [
                    ValidationIssue(
                        location="body", field=name, message="Field required"
                    )
                    for name in missing
                ],
            )
        if media_type == "application/json":
            examples["unknown_field"] = _validation_example(
                "A field that does not exist",
                [
                    ValidationIssue(
                        location="body",
                        field="other",
                        message="Extra inputs are not permitted",
                    )
                ],
            )
    invalid = [
        ValidationIssue(
            location=parameter["in"], field=parameter["name"], message=message
        )
        for parameter in operation.get("parameters", [])
        if (message := _parameter_problem(parameter, schemas))
    ]
    if invalid:
        examples["invalid_parameters"] = _validation_example(
            "Invalid parameters", invalid
        )
    return examples


def _parameter_problem(
    parameter: dict[str, Any], schemas: dict[str, Any]
) -> str | None:
    for variant in _variants(parameter["schema"], schemas):
        if "minimum" in variant:
            return f"Input should be greater than or equal to {variant['minimum']}"
        if variant.get("format") == "uuid":
            return (
                "Input should be a valid UUID, invalid length: expected length 32 "
                "for simple format, found 3"
            )
        if variant.get("format") == "date":
            return "Input should be a valid date or datetime, input is too short"
    return None


def _document_validation(operation: dict[str, Any], schemas: dict[str, Any]) -> None:
    if not (operation.get("parameters") or "requestBody" in operation):
        return
    reference = {"$ref": "#/components/schemas/ValidationErrorResponse"}
    examples = _validation_examples(operation, schemas)
    response = operation["responses"].get("422")
    if response is None or "HTTPValidationError" in str(response):
        operation["responses"]["422"] = {
            "description": "The request is not valid",
            "content": {
                "application/json": {"schema": reference, "examples": examples}
            },
        }
        return
    # The operation also has its own 422 errors.
    content = response["content"]["application/json"]
    content["schema"] = {"anyOf": [content["schema"], reference]}
    content["examples"] = examples | content["examples"]
    response["description"] += "; or the request is not valid"

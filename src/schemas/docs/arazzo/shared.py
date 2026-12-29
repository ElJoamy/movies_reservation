from typing import Any

CREDENTIALS: dict[str, Any] = {
    "email": {"type": "string", "format": "email", "description": "Account email"},
    "password": {
        "type": "string",
        "format": "password",
        "description": "Account password",
    },
}


def step(
    step_id: str,
    operation_id: str,
    description: str,
    *,
    status: int = 200,
    parameters: dict[str, tuple[str, Any]] | None = None,
    body: dict[str, Any] | None = None,
    content_type: str = "application/json",
    outputs: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Build a step; `parameters` maps each name to its location and value."""
    result: dict[str, Any] = {
        "stepId": step_id,
        "operationId": operation_id,
        "description": description,
        "successCriteria": [{"condition": f"$statusCode == {status}"}],
    }
    if parameters:
        result["parameters"] = [
            {"name": name, "in": location, "value": value}
            for name, (location, value) in parameters.items()
        ]
    if body:
        result["requestBody"] = {"contentType": content_type, "payload": body}
    if outputs:
        result["outputs"] = {
            name: f"$response.body#/data{pointer}" for name, pointer in outputs.items()
        }
    return result


def login() -> dict[str, Any]:
    return step(
        "login",
        "login",
        "Start the session and keep its cookies and CSRF value.",
        body={"email": "$inputs.email", "password": "$inputs.password"},
        outputs={"csrfToken": "/csrf_token", "userId": "/user/id"},
    )


def text(description: str) -> dict[str, str]:
    return {"type": "string", "description": description}


def day(description: str) -> dict[str, str]:
    return {"type": "string", "format": "date", "description": description}


def identifier(description: str) -> dict[str, Any]:
    return {"type": "integer", "minimum": 1, "description": description}


def inputs(properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
    }

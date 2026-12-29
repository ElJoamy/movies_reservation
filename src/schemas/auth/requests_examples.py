"""Named request examples for the documentation. A test validates them."""

from fastapi.openapi.models import Example

from src.schemas.common.examples import request_example

REGISTER_USER_REQUESTS: dict[str, Example] = {
    "new_user": request_example(
        "Create an account",
        {
            "full_name": "Ana Rojas",
            "email": "ana@example.com",
            "password": "Cinema-2580",
        },
    )
}
LOGIN_REQUESTS: dict[str, Example] = {
    "credentials": request_example(
        "Email and password",
        {"email": "ana@example.com", "password": "Cinema-2580"},
    )
}

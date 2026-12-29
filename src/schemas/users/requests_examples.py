"""Named request examples for the documentation. A test validates them."""

from fastapi.openapi.models import Example

from src.schemas.common.examples import request_example

UPDATE_MY_PROFILE_REQUESTS: dict[str, Example] = {
    "full_name": request_example("Correct the name", {"full_name": "Ana Rojas Vargas"}),
    "trimmed": request_example(
        "Spaces around it are removed", {"full_name": "  Ana Rojas "}
    ),
}
CHANGE_MY_PASSWORD_REQUESTS: dict[str, Example] = {
    "change": request_example(
        "Replace the password",
        {"current_password": "Cinema-2580", "new_password": "Theater-1470"},
    )
}
CHANGE_USER_ROLE_REQUESTS: dict[str, Example] = {
    "promote": request_example("Make the user an admin", {"role": "admin"}),
    "demote": request_example("Back to a regular user", {"role": "user"}),
}

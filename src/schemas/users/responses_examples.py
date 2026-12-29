from typing import Any

from src.schemas.common.examples import Examples, example, listing

_ADMIN_ID = "a81d4f6e-2c93-4b7a-8e15-60f3c7d9be24"
USER: dict[str, Any] = {
    "id": "3f2b8c1e-7a54-4d0b-9c36-5e1f0a9d2b47",
    "full_name": "Ana Rojas",
    "email": "ana@example.com",
    "role": "user",
    "photo_url": None,
    "created_at": "2030-05-01T14:30:00Z",
}
_WITH_PHOTO = USER | {"photo_url": f"/api/v1/users/{USER['id']}/photo"}
ADMIN = USER | {
    "id": _ADMIN_ID,
    "full_name": "Luis Vargas",
    "email": "luis@example.com",
    "role": "admin",
    "photo_url": f"/api/v1/users/{_ADMIN_ID}/photo",
}
_CSRF = "q5Yw0mC1xVbR8sN3uTzK7pLhE2dGfJ9a"


def session(user: dict[str, Any]) -> dict[str, Any]:
    return {"user": user, "csrf_token": _CSRF}


GET_MY_PROFILE_EXAMPLES: Examples = {
    "without_photo": example("Without photo", "Profile retrieved", USER),
    "with_photo": example("With photo", "Profile retrieved", _WITH_PHOTO),
}
UPDATE_MY_PROFILE_EXAMPLES: Examples = {
    "updated": example(
        "New name", "Profile updated", USER | {"full_name": "Ana Rojas Vargas"}
    )
}
SET_MY_PHOTO_EXAMPLES: Examples = {
    "updated": example("Photo saved", "Photo updated", _WITH_PHOTO)
}
CHANGE_MY_PASSWORD_EXAMPLES: Examples = {
    "changed": example("New cookies and CSRF value", "Password changed", session(USER))
}
LIST_USERS_EXAMPLES: Examples = listing(
    "Users retrieved", [ADMIN, USER], 42, "Nobody matches"
)
CHANGE_USER_ROLE_EXAMPLES: Examples = {
    "promoted": example("New admin", "Role updated", USER | {"role": "admin"}),
    "demoted": example("Regular user again", "Role updated", USER),
}

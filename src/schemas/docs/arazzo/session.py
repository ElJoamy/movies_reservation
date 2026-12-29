from typing import Any

from src.schemas.docs.arazzo.shared import CREDENTIALS, inputs, login, step, text

_PROFILE = {"full_name": text("Full name")}


def workflows() -> list[dict[str, Any]]:
    fields = {**CREDENTIALS, **_PROFILE}
    return [
        {
            "workflowId": "registerAndLogin",
            "summary": "How to create an account and use it",
            "description": "Register, start a session and read the profile.",
            "inputs": inputs(fields),
            "steps": [
                step(
                    "register",
                    "registerUser",
                    "Create the regular user.",
                    status=201,
                    body={name: f"$inputs.{name}" for name in fields},
                    outputs={"userId": "/id"},
                ),
                login(),
                step(
                    "profile",
                    "getMyProfile",
                    "Confirm the session.",
                    outputs={"role": "/role"},
                ),
            ],
            "outputs": {
                "userId": "$steps.register.outputs.userId",
                "role": "$steps.profile.outputs.role",
            },
        },
        {
            "workflowId": "keepSession",
            "summary": "How to stay logged in, and how to log out",
            "description": (
                "The access token lasts minutes. Before it expires, or after a `401`, "
                "renew the session; every renewal returns another CSRF value. Logging "
                "out closes the session."
            ),
            "inputs": inputs(CREDENTIALS),
            "steps": [
                login(),
                step(
                    "refresh",
                    "refreshSession",
                    "Replace both tokens, with the CSRF header of the login.",
                    outputs={"csrfToken": "/csrf_token"},
                ),
                step(
                    "logout",
                    "logout",
                    "End the session, with the CSRF header of the renewal.",
                    status=204,
                ),
            ],
            "outputs": {"csrfToken": "$steps.refresh.outputs.csrfToken"},
        },
        {
            "workflowId": "manageAccount",
            "summary": "How to change my data, photo and password",
            "description": (
                "Correct the profile, upload a photo, see it and remove it, and "
                "replace the password, which ends the other sessions."
            ),
            "inputs": inputs(
                {
                    **CREDENTIALS,
                    "full_name": text("Corrected name"),
                    "photo": {
                        "type": "string",
                        "format": "binary",
                        "description": "JPEG, PNG or WebP image",
                    },
                    "new_password": text("New password"),
                }
            ),
            "steps": [
                login(),
                step(
                    "profile",
                    "updateMyProfile",
                    "Send only the fields that change.",
                    body={"full_name": "$inputs.full_name"},
                    outputs={"fullName": "/full_name"},
                ),
                step(
                    "upload",
                    "setMyPhoto",
                    "Upload the image as a form.",
                    body={"photo": "$inputs.photo"},
                    content_type="multipart/form-data",
                    outputs={"photoUrl": "/photo_url"},
                ),
                step(
                    "photo",
                    "getUserPhoto",
                    "Download it. Only the owner and the admins can.",
                    parameters={"user_id": ("path", "$steps.login.outputs.userId")},
                ),
                step("remove", "deleteMyPhoto", "Remove the photo.", status=204),
                step(
                    "password",
                    "changeMyPassword",
                    "Replace the password; the response has the new CSRF value.",
                    body={
                        "current_password": "$inputs.password",
                        "new_password": "$inputs.new_password",
                    },
                    outputs={"csrfToken": "/csrf_token"},
                ),
            ],
            "outputs": {
                "fullName": "$steps.profile.outputs.fullName",
                "photoUrl": "$steps.upload.outputs.photoUrl",
            },
        },
        {
            "workflowId": "closeSessions",
            "summary": "How to see where my account is open, and close it there",
            "description": (
                "Review the open sessions, close the one before this, and then all the "
                "others. It needs another open session."
            ),
            "inputs": inputs(CREDENTIALS),
            "steps": [
                login(),
                step(
                    "sessions",
                    "listSessions",
                    "The first one is the most recent: this one.",
                    outputs={"otherId": "/1/id", "otherAddress": "/1/ip_address"},
                ),
                step(
                    "close",
                    "revokeSession",
                    "Close the other device.",
                    status=204,
                    parameters={
                        "session_id": ("path", "$steps.sessions.outputs.otherId")
                    },
                ),
                step(
                    "closeOthers",
                    "revokeOtherSessions",
                    "Close whatever remains, except this session.",
                    outputs={"revoked": "/revoked"},
                ),
            ],
            "outputs": {
                "otherAddress": "$steps.sessions.outputs.otherAddress",
                "revoked": "$steps.closeOthers.outputs.revoked",
            },
        },
    ]

from pydantic import Field, SecretStr

from src.models.user_models import Role
from src.schemas.common.fields import (
    FullName,
    Password,
    PatchModel,
    RequestModel,
)
from src.schemas.common.pagination import PageParams


class ProfileUpdateRequest(PatchModel):
    full_name: FullName | None = Field(
        default=None, description="Full name", examples=["Ana Rojas"]
    )


class PasswordChangeRequest(RequestModel):
    current_password: SecretStr = Field(
        max_length=128, description="Current password", examples=["Cinema-2580"]
    )
    new_password: Password = Field(
        description="New password, with the same rules as registration",
        examples=["Theater-1470"],
    )


class RoleUpdateRequest(RequestModel):
    role: Role = Field(description="New role", examples=["admin"])


class UserFilters(PageParams):
    search: str | None = Field(
        default=None, max_length=100, description="Part of the name or email"
    )
    role: Role | None = Field(default=None, description="Only this role")

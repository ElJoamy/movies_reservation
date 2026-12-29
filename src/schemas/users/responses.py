from datetime import datetime

from pydantic import Field

from src.models.user_models import Role, User
from src.schemas.common.fields import (
    OrmModel,
)


class UserSummary(OrmModel):
    id: str = Field(
        description="User identifier", examples=["3f2b8c1e-7a54-4d0b-9c36-5e1f0a9d2b47"]
    )
    full_name: str = Field(description="Full name", examples=["Ana Rojas"])
    email: str = Field(description="Account email", examples=["ana@example.com"])

    @classmethod
    def of(cls, user: User) -> "UserSummary":
        return UserSummary(
            id=user.public_id, full_name=user.full_name, email=user.email
        )


class UserResponse(UserSummary):
    role: Role = Field(description="Authorization role")
    photo_url: str | None = Field(
        description="Path of the profile photo, or null without one",
        examples=["/api/v1/users/3f2b8c1e-7a54-4d0b-9c36-5e1f0a9d2b47/photo"],
    )
    created_at: datetime = Field(description="Registration instant in UTC")

    @classmethod
    def of(cls, user: User) -> "UserResponse":
        return cls(
            id=user.public_id,
            full_name=user.full_name,
            email=user.email,
            role=user.role,
            photo_url=(
                f"/api/v1/users/{user.public_id}/photo" if user.photo_filename else None
            ),
            created_at=user.created_at,
        )

from pydantic import Field

from src.schemas.common.fields import OrmModel
from src.schemas.users.responses import UserResponse


class SessionResponse(OrmModel):
    user: UserResponse = Field(description="Authenticated user")
    csrf_token: str = Field(
        description="Value for the X-CSRF-Token header of every write request"
    )

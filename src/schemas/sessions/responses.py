from datetime import datetime

from pydantic import Field

from src.models.user_models import UserSession
from src.schemas.common.fields import OrmModel


class ActiveSessionResponse(OrmModel):
    id: str = Field(
        description="Session identifier",
        examples=["0b0d4f0e-8f0c-4d0a-8a33-2f4c9d6b1e20"],
    )
    current: bool = Field(description="Whether this request uses the session")
    ip_address: str | None = Field(description="Last address")
    country_code: str | None = Field(description="ISO country of the address")
    country: str | None = Field(description="Approximate country")
    city: str | None = Field(description="Approximate city")
    device_type: str | None = Field(description="pc, mobile, tablet or bot")
    os: str | None = Field(description="Operating system")
    client: str | None = Field(description="Browser or application")
    created_at: datetime = Field(description="Login instant in UTC")
    last_refreshed_at: datetime = Field(description="Last renewal instant in UTC")
    expires_at: datetime = Field(description="When it ends without a renewal, in UTC")

    @classmethod
    def of(cls, session: UserSession, current_id: str) -> "ActiveSessionResponse":
        return cls(
            id=session.public_id,
            current=session.public_id == current_id,
            ip_address=session.ip_address,
            country_code=session.country_code,
            country=session.country,
            city=session.city,
            device_type=session.device_type,
            os=_join(session.os_name, session.os_version),
            client=_join(session.client_name, session.client_version),
            created_at=session.created_at,
            last_refreshed_at=session.last_refreshed_at,
            expires_at=session.expires_at,
        )


class RevokedSessionsResponse(OrmModel):
    revoked: int = Field(description="Sessions closed", examples=[2])


def _join(name: str | None, version: str | None) -> str | None:
    return " ".join(part for part in (name, version) if part) or None

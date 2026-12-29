from pydantic import EmailStr, Field, SecretStr

from src.schemas.common.fields import (
    Email,
    FullName,
    Password,
    RequestModel,
)


class RegisterRequest(RequestModel):
    full_name: FullName = Field(description="Full name", examples=["Ana Rojas"])
    email: Email = Field(
        description="Unique email; disposable domains are rejected",
        examples=["ana@example.com"],
    )
    password: Password = Field(
        description=(
            "8-128 characters with upper and lower case, a number and a symbol, "
            "without sequential digits such as 123"
        ),
        examples=["Cinema-2580"],
    )


class LoginRequest(RequestModel):
    email: EmailStr = Field(description="Account email", examples=["ana@example.com"])
    password: SecretStr = Field(
        max_length=128, description="Account password", examples=["Cinema-2580"]
    )

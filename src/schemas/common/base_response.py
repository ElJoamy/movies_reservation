from typing import Literal, Self

from pydantic import BaseModel, Field


class BaseResponse[DataT](BaseModel):
    """Envelope shared by every JSON response."""

    success: Literal[True] = Field(default=True, description="Always true on success")
    data: DataT = Field(description="Response payload")
    message: str = Field(description="Human-readable result")
    error: None = Field(default=None, description="Always null on success")

    @classmethod
    def ok(cls, data: DataT, message: str) -> Self:
        return cls(data=data, message=message)

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class AgentMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class AgentGame(BaseModel):
    """Game the chat was started in. Absent when none was detected."""

    id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    version: str | None = Field(default=None, max_length=64)

    @field_validator("id", "name", mode="before")
    @classmethod
    def strip_required(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("version", mode="before")
    @classmethod
    def strip_version(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        return value.strip() or None


class AgentRequest(BaseModel):
    messages: list[AgentMessage] = Field(..., min_length=1)
    game: AgentGame | None = None
    # Fallback when a caller omits the field. The overlay sends its own choice.
    effort: Literal["fast", "low", "medium", "high", "xhigh", "ultra"] = "fast"


class StreamEvent(BaseModel):
    type: Literal["content_delta", "error", "done"]
    content: str | None = None

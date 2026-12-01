from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class SearchMode(str, Enum):
    FAST = "fast"
    PRO = "pro"


class SearchMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class SearchRequest(BaseModel):
    messages: list[SearchMessage] = Field(..., min_length=1)
    search: SearchMode = SearchMode.FAST


class StreamEvent(BaseModel):
    type: Literal["content_delta", "error", "done"]
    content: str | None = None

from typing import Literal

from pydantic import BaseModel


class Message(BaseModel):
    """One entry in the conversation."""

    role: Literal["system", "user", "assistant"]
    content: str


class Usage(BaseModel):
    """Tokens spent on one request. This is what a provider charges for."""

    prompt_tokens: int = 0
    completion_tokens: int = 0


class Reply(BaseModel):
    """What came back from the model."""

    text: str
    usage: Usage

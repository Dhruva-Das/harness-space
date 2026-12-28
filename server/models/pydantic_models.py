from typing import Literal

from pydantic import BaseModel, Field


class Message(BaseModel):
    """One entry in the conversation."""

    role: Literal["system", "user", "assistant"]
    content: str


class Usage(BaseModel):
    """Tokens spent on one request. This is what a provider charges for."""

    prompt_tokens: int = 0
    completion_tokens: int = 0


class ToolCall(BaseModel):
    """The model asking us to run something. It can't run anything itself."""

    id: str
    name: str
    arguments: str  # JSON written by the model, so it may be wrong


class Reply(BaseModel):
    """What came back from the model."""

    text: str
    tool_calls: list[ToolCall] = []
    usage: Usage


class ShellArguments(BaseModel):
    """What the model has to send when it uses the shell tool."""

    command: str = Field(description="The command to run")


class CommandResult(BaseModel):
    """What happened when a command ran."""

    output: str
    exit_code: int | None  # None when it was stopped for taking too long

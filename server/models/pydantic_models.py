from collections.abc import Callable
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


class ToolResult(BaseModel):
    """What a tool gives back. The text is written for the model to read."""

    text: str
    ok: bool = True


class Tool(BaseModel):
    """Something the model may ask for: a description, plus the function that does it."""

    name: str
    description: str
    arguments: type[BaseModel]  # the class that describes and checks the arguments
    run: Callable[[BaseModel], ToolResult]

    def definition(self) -> dict:
        """The tool described the way the model provider wants it."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.arguments.model_json_schema(),
            },
        }


class ShellArguments(BaseModel):
    """What the model has to send when it uses the shell tool."""

    command: str = Field(description="The command to run")


class CommandResult(BaseModel):
    """What happened when a command ran."""

    output: str
    exit_code: int | None  # None when it was stopped for taking too long


class ReadFileArguments(BaseModel):
    """What the model has to send when it uses the read_file tool."""

    path: str = Field(description="The file to read; relative paths start in the current folder")
    start_line: int = Field(default=1, ge=1, description="The first line to read")
    line_count: int = Field(default=400, ge=1, le=2000, description="How many lines to read")

from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


Permission = Literal["allow", "ask", "block"]  # what may happen with a tool call
Answer = Literal["yes", "always", "no"]  # what the user says when asked about one



class ToolCall(BaseModel):
    """The model asking us to run something. It can't run anything itself."""

    id: str
    name: str
    arguments: str  # JSON written by the model, so it may be wrong
    extra_content: dict | None = None  # Gemini's notes to itself; it wants them back unchanged

    def for_provider(self) -> dict:
        """The call the way the model provider wants it."""
        call = {
            "id": self.id,
            "type": "function",
            "function": {"name": self.name, "arguments": self.arguments},
        }
        if self.extra_content:
            call["extra_content"] = self.extra_content
        return call


class PlanStep(BaseModel):
    """One step of the plan the model makes for a bigger job."""

    text: str = Field(min_length=1, max_length=200, description="What to do, in a few words")
    status: Literal["open", "doing", "done"] = Field(default="open", description="How far this step is")

    def line(self) -> str:
        """The step with a box in front of it, the way a checklist is written."""
        box = {"open": "[ ]", "doing": "[>]", "done": "[x]"}[self.status]
        return f"{box} {self.text}"


class Message(BaseModel):
    """One entry in the conversation."""

    role: Literal["system", "user", "assistant", "tool"]
    content: str
    tool_calls: list[ToolCall] = []  # what the assistant asked for
    tool_call_id: str | None = None  # which of those calls a tool message answers
    files: dict[Path, str] = {}  # fingerprints of the files this message showed the model
    plan: list[PlanStep] | None = None  # the plan, if this message is the result of changing it
    summary: bool = False  # whether it stands for messages that were removed

    def for_provider(self) -> dict:
        """The message the way the model provider wants it."""
        message = {"role": self.role, "content": self.content}
        if self.tool_calls:
            message["tool_calls"] = [call.for_provider() for call in self.tool_calls]
        if self.tool_call_id:
            message["tool_call_id"] = self.tool_call_id
        return message


class Usage(BaseModel):
    """Tokens spent on one request. This is what a provider charges for."""

    prompt_tokens: int = 0
    completion_tokens: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            prompt_tokens=self.prompt_tokens + other.prompt_tokens,
            completion_tokens=self.completion_tokens + other.completion_tokens,
        )

    def __sub__(self, other: "Usage") -> "Usage":
        return Usage(
            prompt_tokens=self.prompt_tokens - other.prompt_tokens,
            completion_tokens=self.completion_tokens - other.completion_tokens,
        )


class Reply(BaseModel):
    """What came back from the model."""

    text: str
    tool_calls: list[ToolCall] = []
    usage: Usage


class ToolResult(BaseModel):
    """What a tool gives back. The text is written for the model to read."""

    text: str
    ok: bool = True
    plan: list[PlanStep] | None = None  # None when the plan stays as it is
    usage: Usage | None = None  # tokens, when the tool asked a model itself


class Tool(BaseModel):
    """Something the model may ask for: a description, plus the function that does it."""

    name: str
    description: str
    arguments: type[BaseModel]  # the class that describes and checks the arguments
    parameters: dict | None = None  # a description from elsewhere, for tools that check their arguments themselves
    run: Callable[[BaseModel], ToolResult]
    preview: Callable[[BaseModel], str] | None = None  # shows what would happen, before the user decides
    permission: Callable[[BaseModel], Permission] = lambda arguments: "ask"  # looks at each call

    def definition(self) -> dict:
        """The tool described the way the model provider wants it."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters or self.arguments.model_json_schema(),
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


class FindFilesArguments(BaseModel):
    """What the model has to send when it uses the find_files tool."""

    files: str = Field(default="*", description="Which files, such as *.py or src/*")


class SearchArguments(BaseModel):
    """What the model has to send when it uses the search tool."""

    pattern: str = Field(min_length=1, description="A regular expression; put (?i) in front to ignore case")
    files: str = Field(default="*", description="Where to look, such as *.py or src/*")


class ExploreArguments(BaseModel):
    """What the model has to send when it uses the explore tool."""

    question: str = Field(
        min_length=1, description="What to find out, with every name and place you already know"
    )


class Skill(BaseModel):
    """Instructions for one kind of work, read from a SKILL.md file."""

    name: str = Field(min_length=1)
    description: str = Field(min_length=1)  # always in the prompt, so keep it short
    instructions: str = Field(min_length=1)  # only sent when the model opens the skill
    folder: Path


class SkillSearch(BaseModel):
    """The skills that were found, and what was wrong with the others."""

    skills: list[Skill]
    problems: list[str]


class OpenSkillArguments(BaseModel):
    """What the model has to send when it uses the open_skill tool."""

    name: str = Field(description="The skill's name, as it is in the list")


class WriteFileArguments(BaseModel):
    """What the model has to send when it uses the write_file tool."""

    path: str = Field(description="The file to write; missing folders are created")
    content: str = Field(description="Everything the file should contain")


class EditFileArguments(BaseModel):
    """What the model has to send when it uses the edit_file tool."""

    path: str = Field(description="The file to change")
    old_text: str = Field(min_length=1, description="The exact text to replace, without line numbers")
    new_text: str = Field(description="The text to put in its place")
    replace_all: bool = Field(default=False, description="Change every place where old_text occurs")


class PlanArguments(BaseModel):
    """What the model has to send when it uses the update_plan tool."""

    steps: list[PlanStep] = Field(max_length=20, description="The whole plan, in order")


class FileChange(BaseModel):
    """A change to a file that has been worked out but not saved."""

    path: Path
    before: str | None  # None when the file is new
    after: str


class LiveFacts(BaseModel):
    """What is true right now, and may be different a minute later."""

    time: datetime
    branch: str | None = None  # None outside a git project
    changed_files: int = 0
    outdated: list[Path] = []  # files the model has an old copy of


class ChatHeader(BaseModel):
    """The first line of a saved chat."""

    folder: Path  # where it was held; only listed there
    started: datetime


class ChatEntry(BaseModel):
    """Every other line of a saved chat: one thing that happened."""

    message: Message | None = None
    usage: Usage | None = None
    keep: int | None = None  # a rewind: only this many messages were kept
    replaced: int | None = None  # the message is a summary of everything before this place


class SavedChat(BaseModel):
    """A chat in the list of saved chats."""

    file: Path
    folder: Path
    last_used: datetime
    title: str


class ToolRecord(BaseModel):
    """One tool call in a report."""

    name: str
    arguments: str
    ok: bool
    result: str


class Report(BaseModel):
    """What happened in one task, for the program that started it."""

    ok: bool
    answer: str
    error: str | None
    tools: list[ToolRecord]
    notes: list[str]
    usage: Usage


class CustomArgument(BaseModel):
    """One argument of a tool from a settings file."""

    model_config = ConfigDict(extra="forbid")  # a misspelled setting is an error, not a surprise

    type: Literal["string", "integer", "number", "boolean"] = "string"
    description: str = ""
    required: bool = True


class CustomTool(BaseModel):
    """A tool from a settings file: a command that gets its arguments as JSON."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_]{0,40}$")
    description: str = Field(min_length=1)
    command: str = Field(min_length=1)
    arguments: dict[str, CustomArgument] = {}
    permission: Literal["allow", "ask"] = "ask"

    @field_validator("arguments")
    @classmethod
    def usable_names(cls, arguments: dict[str, CustomArgument]) -> dict[str, CustomArgument]:
        """They become the fields of a class, so they can't be called like something it already has."""
        for name in arguments:
            if not name.isidentifier() or name.startswith(("_", "model_")) or hasattr(BaseModel, name):
                raise ValueError(f"an argument can't be called {name!r}")
        return arguments


class AnyArguments(BaseModel):
    """Arguments that someone else checks: the server that has the tool."""

    model_config = ConfigDict(extra="allow")


class Server(BaseModel):
    """An MCP server from a settings file: a program to start, or a web address."""

    model_config = ConfigDict(extra="forbid")

    command: str | None = None
    args: list[str] = []
    env: dict[str, str] = {}
    url: str | None = None
    headers: dict[str, str] = {}
    allow: list[str] = []  # its tools that need no question

    @model_validator(mode="after")
    def one_of_both(self) -> "Server":
        if bool(self.command) == bool(self.url):
            raise ValueError("a server needs either a command or a url")
        return self


class CustomSettings(BaseModel):
    """Everything in a .hspace/settings.json file."""

    model_config = ConfigDict(extra="forbid")

    instructions: str = ""  # added to the system prompt
    commands: dict[str, Permission] = {}  # the start of a command, and whether it may run
    tools: list[CustomTool] = []
    servers: dict[Annotated[str, Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{0,19}$")], Server] = {}
    trusted_projects: list[Path] = []  # only counts in the file in your home folder

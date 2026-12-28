from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel, ValidationError

from models.pydantic_models import (
    Answer,
    EditFileArguments,
    ReadFileArguments,
    Tool,
    ToolCall,
    ToolResult,
    WriteFileArguments,
)
from utils.errors import ToolError

FILE_ARGUMENTS = (ReadFileArguments, WriteFileArguments, EditFileArguments)


class Toolbox:
    """The tools the model may use, found by name."""

    def __init__(self, tools: list[Tool]) -> None:
        self.tools = {tool.name: tool for tool in tools}
        self.always: set[str] = set()  # what the user said "always" to, until the program ends

    def definitions(self) -> list[dict]:
        """Every tool described the way the model provider wants it."""
        return [tool.definition() for tool in self.tools.values()]

    def run(self, call: ToolCall, confirm: Callable[[Tool, str], Answer]) -> ToolResult:
        """
        Do what the model asked for, if it may.

        The tool says whether a call is allowed, blocked, or needs a yes. Only
        then is the user asked, through `confirm`.

        Whatever goes wrong comes back as a result, never as a crash: the
        model makes mistakes, and it can only correct one that it can read.
        """
        tool = self.tools.get(call.name)
        if tool is None:
            known = ", ".join(self.tools)
            return failed(f"There is no tool called {call.name}. You have: {known}")
        try:
            arguments = tool.arguments.model_validate_json(call.arguments)
        except ValidationError as error:
            return failed(f"Wrong arguments for {call.name}: {explain(error)}")

        try:
            permission = tool.permission(arguments)
            if permission == "block":
                return failed("This is never allowed here, so it did not run. Don't try it another way.")
            if permission == "ask" and scope(tool, arguments) not in self.always:
                # Working out the preview finds most problems, so the user is not
                # asked about something that can't work.
                preview = tool.preview(arguments) if tool.preview else describe(arguments)
                answer = confirm(tool, preview)
                if answer == "no":
                    return failed(
                        "The user said no, so it did not run. Don't ask for it again. "
                        "Go on without it, and say in your answer that it was not done."
                    )
                if answer == "always":
                    self.always.add(scope(tool, arguments))
            return tool.run(arguments)
        except ToolError as error:
            return failed(str(error))
        except Exception as error:
            return failed(f"{type(error).__name__}: {error}")


def scope(tool: Tool, arguments: BaseModel) -> str:
    """How far an "always" reaches: the same tool on the same file, or exactly the same call."""
    if isinstance(arguments, FILE_ARGUMENTS):
        return f"{tool.name} {Path(arguments.path).resolve()}"
    return f"{tool.name} {arguments.model_dump_json()}"


def describe(arguments: BaseModel) -> str:
    """The arguments as a list, for tools without a preview of their own."""
    return "\n".join(f"  {name}: {value}" for name, value in arguments.model_dump().items())


def failed(reason: str) -> ToolResult:
    return ToolResult(text=reason, ok=False)


def explain(error: ValidationError) -> str:
    """Everything Pydantic found wrong, in one line."""
    problems = []
    for problem in error.errors():
        field = ".".join(str(part) for part in problem["loc"])
        problems.append(f"{field}: {problem['msg']}" if field else problem["msg"])
    return "; ".join(problems)

from collections.abc import Callable

from pydantic import BaseModel, ValidationError

from models.pydantic_models import Tool, ToolCall, ToolResult
from utils.errors import ToolError


class Toolbox:
    """The tools the model may use, found by name."""

    def __init__(self, tools: list[Tool]) -> None:
        self.tools = {tool.name: tool for tool in tools}

    def definitions(self) -> list[dict]:
        """Every tool described the way the model provider wants it."""
        return [tool.definition() for tool in self.tools.values()]

    def run(self, call: ToolCall, confirm: Callable[[Tool, str], bool]) -> ToolResult:
        """
        Do what the model asked for, if `confirm` agrees.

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
            # Working out the preview finds most problems, so the user is not
            # asked about something that can't work.
            preview = tool.preview(arguments) if tool.preview else describe(arguments)
            if tool.asks and not confirm(tool, preview):
                return failed("The user said no, so it did not run.")
            return tool.run(arguments)
        except ToolError as error:
            return failed(str(error))
        except Exception as error:
            return failed(f"{type(error).__name__}: {error}")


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

from contextlib import AbstractContextManager, nullcontext

from models.pydantic_models import Answer, Tool, ToolCall, ToolRecord, ToolResult, Usage
from utils.screen import Screen


class RecordScreen(Screen):
    """
    A screen for programs: it draws nothing and writes down what happened.

    The agent can't tell the difference. That is why no other file prints.
    """

    def __init__(self, approve: bool = False) -> None:
        super().__init__(approve=approve)
        self.tools: list[ToolRecord] = []
        self.notes: list[str] = []

    def confirm(self, tool: Tool, preview: str) -> Answer:
        """There is nobody to ask."""
        return "yes" if self.approve else "no"

    def result(self, call: ToolCall, result: ToolResult) -> None:
        self.tools.append(ToolRecord(name=call.name, arguments=call.arguments, ok=result.ok, result=result.text))

    def note(self, text: str) -> None:
        self.notes.append(text.strip())

    def reply(self, text: str) -> None:
        """Nothing: the last reply is the answer, and that is in the conversation."""

    def tokens(self, turn: Usage, total: Usage) -> None:
        """Nothing: the report has them."""

    def thinking(self, what: str = "thinking") -> AbstractContextManager:
        return nullcontext()

    def beside(self) -> Screen:
        return self

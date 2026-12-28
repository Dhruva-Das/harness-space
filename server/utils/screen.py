from contextlib import AbstractContextManager

from rich.console import Console
from rich.markdown import Markdown
from rich.text import Text

from models.pydantic_models import Tool, ToolResult, Usage
from utils.text_utils import first_lines

SHOWN_LINES = 10  # of each result; the model gets more
PREVIEW_LINES = 80  # of what the user is asked about


class Screen:
    """Everything the user sees and types. No other file prints or asks."""

    def __init__(self, console: Console | None = None) -> None:
        self.console = console or Console(highlight=False)

    def ask(self) -> str:
        """Wait for the user's next message."""
        self.console.print("\n[bold cyan]you >[/] ", end="")
        return input().strip()

    def confirm(self, tool: Tool, preview: str) -> bool:
        """Show what the model wants to do and ask whether it may."""
        self.console.print(f"\n[bold yellow]{tool.name}[/]")
        colours = {"+": "green", "-": "red", "@": "cyan"} if tool.preview else {}
        for line in first_lines(preview, PREVIEW_LINES).splitlines():
            self.console.print(Text(line, style=colours.get(line[:1], "")))
        self.console.print("[yellow]allow it? y/N >[/] ", end="")
        return input().strip().lower() in ("y", "yes")

    def choose(self, options: list[str]) -> int | None:
        """Let the user pick from a list. None when there is nothing to pick or they don't want to."""
        if not options:
            self.note("There is nothing to choose from yet.")
            return None
        for number, option in enumerate(options, 1):
            self.console.print(Text(f"{number:>3}  {option}"))
        self.console.print("[yellow]number, or enter to cancel >[/] ", end="")
        try:
            answer = input().strip()
        except (EOFError, KeyboardInterrupt):
            return None
        if answer.isdecimal() and 1 <= int(answer) <= len(options):
            return int(answer) - 1
        self.note("Nothing changed.")
        return None

    def reply(self, text: str) -> None:
        """What the model says. Models write Markdown, so it is drawn as Markdown."""
        self.console.print()
        self.console.print(Markdown(text))

    def result(self, result: ToolResult) -> None:
        """The beginning of what a tool returned, or the plan if it changed."""
        if result.plan:
            styles = {"open": "", "doing": "bold yellow", "done": "green"}
            self.console.print()
            for step in result.plan:
                self.console.print(Text(step.line(), style=styles[step.status]))
            return
        style = "dim" if result.ok else "red"
        self.console.print(Text(first_lines(result.text, SHOWN_LINES), style=style))

    def note(self, text: str) -> None:
        """A message from the program itself."""
        self.console.print(Text(text, style="magenta"))

    def tokens(self, turn: Usage, total: Usage) -> None:
        """What the last turn and the whole chat have used."""
        used = f"{turn.prompt_tokens} tokens in, {turn.completion_tokens} out"
        if total != turn:
            used += f"; this chat {total.prompt_tokens} in, {total.completion_tokens} out"
        self.console.print(Text(f"[{used}]", style="dim"))

    def thinking(self) -> AbstractContextManager:
        """An animation for while the model works."""
        return self.console.status("thinking")

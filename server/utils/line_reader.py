from pathlib import Path

from prompt_toolkit import PromptSession
from prompt_toolkit.completion import WordCompleter
from prompt_toolkit.formatted_text import FormattedText
from prompt_toolkit.history import FileHistory
from prompt_toolkit.key_binding import KeyBindings, KeyPressEvent

keys = KeyBindings()


@keys.add("c-j")
def new_line(event: KeyPressEvent) -> None:
    """Ctrl-j starts a new line. Enter sends the message."""
    event.current_buffer.insert_text("\n")


class LineReader:
    """
    The line you type your messages on.

    Python's own input() can't do much: one line only, and it forgets
    everything. This one brings back earlier messages with the up arrow, also
    those from last week, and it completes the commands.
    """

    def __init__(self, commands: list[str]) -> None:
        file = Path.home() / ".hspace" / "typed"
        file.parent.mkdir(parents=True, exist_ok=True)
        self.session = PromptSession(
            history=FileHistory(str(file)),
            completer=WordCompleter(commands, sentence=True),  # sentence: only at the beginning
            key_bindings=keys,
        )

    def read(self) -> str:
        """Wait for a message."""
        return self.session.prompt(FormattedText([("bold ansicyan", "you > ")]))

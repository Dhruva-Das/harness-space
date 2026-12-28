from datetime import datetime
from pathlib import Path
from uuid import uuid4

from pydantic import ValidationError

from models.pydantic_models import ChatEntry, ChatHeader, Message, SavedChat, Usage
from utils.text_utils import one_line


class History:
    """
    The conversation, and its copy on the disk.

    Every message is written the moment it is added, as one line at the end of
    the file. Nothing in the file is ever changed, not even by a rewind, so a
    crash can damage no more than the last line.
    """

    def __init__(self, messages: list[Message], file: Path | None = None) -> None:
        self.messages = messages  # the instructions come first and are never saved
        self.file = file  # None keeps the conversation in memory only
        self.spent = Usage()
        self.size = 0  # tokens in the last request; 0 when we can't know yet

    def add(self, message: Message) -> None:
        """Something was said."""
        self.messages.append(message)
        self.write(ChatEntry(message=message))

    def count(self, usage: Usage) -> None:
        """Tokens were used. They stay used, also after a rewind."""
        self.spent += usage
        self.size = usage.prompt_tokens
        self.write(ChatEntry(usage=usage))

    def rewind(self, keep: int) -> None:
        """Go back to when there were only this many messages."""
        del self.messages[keep:]
        self.size = 0
        self.write(ChatEntry(keep=keep))

    def summarize(self, cut: int, summary: Message) -> None:
        """Put a summary in place of everything between the instructions and `cut`."""
        self.messages[1:cut] = [summary]
        self.size = 0
        self.write(ChatEntry(message=summary, replaced=cut))

    def write(self, entry: ChatEntry) -> None:
        """Add one line to the file. The file is made for the first one, so empty chats leave none."""
        if self.file is None:
            return
        lines = [entry.model_dump_json(exclude_defaults=True)]
        if not self.file.exists():
            self.file.parent.mkdir(parents=True, exist_ok=True)
            header = ChatHeader(folder=Path.cwd(), started=datetime.now())
            lines.insert(0, header.model_dump_json())
        with self.file.open("a", encoding="utf-8", newline="\n") as file:
            file.write("\n".join(lines) + "\n")


def new_chat_file() -> Path:
    """
    Where the next chat is saved.

    In the home folder and not in the project, because a chat can hold private
    things and a project may be shared.
    """
    return chats_folder() / f"{datetime.now():%Y-%m-%d_%H-%M-%S}_{uuid4().hex[:6]}.jsonl"


def chats_folder() -> Path:
    """The folder with all saved chats."""
    return Path.home() / ".hspace" / "chats"


def load_history(file: Path, instructions: Message) -> History:
    """Read a saved chat by going through everything that happened in it, in order."""
    history = History([instructions], file)
    text = file.read_text(encoding="utf-8", errors="replace")
    if not text.endswith("\n"):  # cut off by a crash; the next entry needs its own line
        with file.open("a", encoding="utf-8", newline="\n") as end:
            end.write("\n")

    for line in text.splitlines()[1:]:
        try:
            entry = ChatEntry.model_validate_json(line)
        except ValidationError:
            continue  # a damaged line costs that line, not the chat
        if entry.replaced is not None and entry.message:
            history.messages[1 : entry.replaced] = [entry.message]
            history.size = 0
        elif entry.message:
            history.messages.append(entry.message)
        elif entry.usage:
            history.spent += entry.usage
            history.size = entry.usage.prompt_tokens
        elif entry.keep is not None:
            del history.messages[entry.keep :]
            history.size = 0
    return history


def saved_chats() -> list[SavedChat]:
    """The chats that were held in the current folder, newest first."""
    found = []
    for file in chats_folder().glob("*.jsonl"):
        try:
            chat = describe_chat(file)
        except (OSError, ValueError):
            continue  # not a chat, or a damaged one
        if chat.folder == Path.cwd():
            found.append(chat)
    return sorted(found, key=lambda chat: chat.last_used, reverse=True)


def describe_chat(file: Path) -> SavedChat:
    """What the list of chats shows about one chat. Reads only the beginning of the file."""
    last_used = datetime.fromtimestamp(file.stat().st_mtime)
    with file.open(encoding="utf-8", errors="replace") as lines:
        header = ChatHeader.model_validate_json(next(lines, ""))
        first = ChatEntry.model_validate_json(next(lines, ""))
    title = one_line(first.message.content, 60) if first.message else "(no title)"
    return SavedChat(file=file, folder=header.folder, last_used=last_used, title=title)

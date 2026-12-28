from pathlib import Path

from config import settings
from models.pydantic_models import Message
from services.agent_service import make_room, run_agent
from services.history_service import History, load_history, new_chat_file, saved_chats
from services.model_service import ModelError
from services.sandbox_service import has_sandbox, sandbox_note
from services.seen_service import seen_files
from services.shell_service import SHELL_NAME
from services.skill_service import find_skills, skill_list
from services.toolbox import Toolbox
from utils.screen import Screen
from utils.text_utils import one_line

COMMANDS = {
    "/new": "start a new chat",
    "/chats": "open an earlier chat from this folder",
    "/rewind": "go back to before one of your messages",
    "/compact": "replace the older messages with a summary",
    "/help": "show this list",
    "/exit": "leave (ctrl-c works too)",
}
KEYS = "ctrl-j starts a new line, the up arrow brings back earlier messages"

LISTED_CHATS = 20


class Chat:
    """A conversation that goes on: every message builds on the ones before it."""

    def __init__(self, toolbox: Toolbox, screen: Screen, instructions: str = "") -> None:
        self.toolbox = toolbox
        self.screen = screen
        self.instructions = instructions  # the user's own, from the settings files
        self.screen.commands = list(COMMANDS)
        self.start_over()

    def start_over(self) -> None:
        """Begin an empty chat. The old one stays saved."""
        self.history = History([system_message(self.instructions)], new_chat_file())
        seen_files.forget_all()

    def open(self, file: Path) -> None:
        """Go on with a saved chat."""
        self.history = load_history(file, system_message(self.instructions))
        answer_open_calls(self.history)
        seen_files.restore(self.history.messages)
        said = [message for message in self.history.messages if message.role != "tool" and message.content]
        self.screen.note(f"Going on with a chat that used {self.history.spent.prompt_tokens} input tokens so far.")
        if said[-1].role == "assistant":
            self.screen.reply(said[-1].content)

    def open_last(self) -> None:
        """Go on with the chat that was used last in this folder."""
        chats = saved_chats()
        if chats:
            self.open(chats[0].file)
        else:
            self.screen.note("There is no saved chat for this folder yet, so this is a new one.")

    def pick_chat(self) -> None:
        """Let the user choose one of the saved chats."""
        chats = saved_chats()[:LISTED_CHATS]
        number = self.screen.choose([f"{chat.last_used:%d %b %H:%M}  {chat.title}" for chat in chats])
        if number is not None:
            self.open(chats[number].file)

    def rewind(self) -> None:
        """Let the user choose a message, and forget it and everything after it."""
        messages = self.history.messages
        places = [place for place, message in enumerate(messages) if message.role == "user" and not message.summary]
        number = self.screen.choose([one_line(messages[place].content, 70) for place in places])
        if number is not None:
            self.history.rewind(places[number])
            seen_files.restore(self.history.messages)
            self.screen.note("The chat is back to before that message. Files on your disk did not change.")

    def send(self, text: str) -> None:
        """Give the agent a message and let it work until it is done."""
        self.history.add(Message(role="user", content=text))
        try:
            turn = run_agent(self.history, self.toolbox, self.screen)
        finally:
            answer_open_calls(self.history)
        self.screen.tokens(turn, self.history.spent)

    def run(self) -> None:
        """Talk with the user until they leave."""
        self.screen.note(f"{settings.MODEL_NAME} in {Path.cwd()}\nsandbox for commands: {'on' if has_sandbox() else 'off'}\n/help shows the commands")
        while True:
            try:
                text = self.screen.ask()
            except (EOFError, KeyboardInterrupt):
                break
            if text == "/exit":
                break
            elif text == "/new":
                self.start_over()
                self.screen.note("New chat.")
            elif text == "/chats":
                self.pick_chat()
            elif text == "/rewind":
                self.rewind()
            elif text == "/compact":
                make_room(self.history, self.screen)
            elif text.startswith("/"):
                self.show_help()
            elif text:
                self.try_to_send(text)
        self.screen.note("Bye!")

    def show_help(self) -> None:
        """List the commands and the special keys."""
        lines = [f"{name:<9} {what}" for name, what in COMMANDS.items()]
        self.screen.note("\n".join([*lines, KEYS]))

    def try_to_send(self, text: str) -> None:
        """Send a message. A problem ends this turn, but not the chat."""
        try:
            self.send(text)
        except (ModelError, OSError) as error:  # OSError: the chat could not be saved
            self.screen.note(str(error))
        except KeyboardInterrupt:
            self.screen.note("\nStopped. You can go on with another message.")


def system_message(instructions: str = "") -> Message:
    """The instructions for the model, with the facts about this computer and the user's own wishes."""
    template = settings.PROMPT_PATH.read_text(encoding="utf-8")
    facts = template.format(folder=Path.cwd(), shell=SHELL_NAME, sandbox=sandbox_note())
    return Message(role="system", content=facts + skill_list(find_skills().skills) + (instructions and f"\n{instructions}\n"))


def answer_open_calls(history: History) -> None:
    """
    Give every tool call a result, also when the turn was cut short.

    A provider refuses a conversation in which a call was never answered, so
    without this one ctrl-c would make the rest of the chat unusable.
    """
    answered = {message.tool_call_id for message in history.messages}
    for message in list(history.messages):
        for call in message.tool_calls:
            if call.id not in answered:
                text = "This was interrupted, so there is no result."
                history.add(Message(role="tool", content=text, tool_call_id=call.id))

from pathlib import Path

from config import settings
from models.pydantic_models import Message, Usage
from services.agent_service import run_agent
from services.model_service import ModelError
from services.seen_service import seen_files
from services.shell_service import SHELL_NAME
from services.skill_service import find_skills, skill_list
from services.toolbox import Toolbox
from utils.screen import Screen

HELP = """\
/new    forget this chat and start a new one
/help   show this list
/exit   leave (ctrl-c works too)"""


class Chat:
    """A conversation that goes on: every message builds on the ones before it."""

    def __init__(self, toolbox: Toolbox, screen: Screen) -> None:
        self.toolbox = toolbox
        self.screen = screen
        self.start_over()

    def start_over(self) -> None:
        """Forget everything except the instructions."""
        self.messages = [Message(role="system", content=system_prompt())]
        self.spent = Usage()
        seen_files.forget_all()

    def send(self, text: str) -> None:
        """Give the agent a message and let it work until it is done."""
        self.messages.append(Message(role="user", content=text))
        try:
            turn = run_agent(self.messages, self.toolbox, self.screen)
        finally:
            answer_open_calls(self.messages)
        self.spent += turn
        self.screen.tokens(turn, self.spent)

    def run(self) -> None:
        """Talk with the user until they leave."""
        self.screen.note(f"{settings.MODEL_NAME} in {Path.cwd()}\n/help shows the commands")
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
            elif text.startswith("/"):
                self.screen.note(HELP)
            elif text:
                self.try_to_send(text)
        self.screen.note("Bye!")

    def try_to_send(self, text: str) -> None:
        """Send a message. A problem ends this turn, but not the chat."""
        try:
            self.send(text)
        except ModelError as error:
            self.screen.note(str(error))
        except KeyboardInterrupt:
            self.screen.note("\nStopped. You can go on with another message.")


def system_prompt() -> str:
    """The instructions for the model, with the facts about this computer filled in."""
    template = settings.PROMPT_PATH.read_text(encoding="utf-8")
    facts = template.format(folder=Path.cwd(), shell=SHELL_NAME)
    return facts + skill_list(find_skills().skills)


def answer_open_calls(messages: list[Message]) -> None:
    """
    Give every tool call a result, also when the turn was cut short.

    A provider refuses a conversation in which a call was never answered, so
    without this one ctrl-c would make the rest of the chat unusable.
    """
    answered = {message.tool_call_id for message in messages}
    for message in list(messages):
        for call in message.tool_calls:
            if call.id not in answered:
                text = "This was interrupted, so there is no result."
                messages.append(Message(role="tool", content=text, tool_call_id=call.id))

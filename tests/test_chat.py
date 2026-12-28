import io

import pytest
from rich.console import Console

from models.pydantic_models import ShellArguments, ToolCall
from services.chat_service import Chat
from services.plan_service import update_plan_tool
from services.shell_service import shell_tool
from services.toolbox import Toolbox
from utils.screen import Screen


@pytest.fixture
def talk(monkeypatch):
    """talk("hi", ...) types these lines into a new chat and returns (chat, what was shown)."""

    def start(*lines: object) -> tuple[Chat, str]:
        typed = iter(lines)

        def answer() -> str:
            line = next(typed, EOFError())
            if isinstance(line, BaseException):
                raise line
            return line

        monkeypatch.setattr("builtins.input", answer)
        shown = io.StringIO()
        chat = Chat(Toolbox([shell_tool, update_plan_tool]), Screen(Console(file=shown, width=100)))
        chat.run()
        return chat, shown.getvalue()

    return start


def test_every_message_builds_on_the_ones_before(provider, talk):
    fake = provider(["Hello Asha", "Your name is Asha"])
    _, shown = talk("I am Asha", "", "what is my name?", "/exit")
    sent = [message["content"] for message in fake.requests[1]["messages"][1:]]
    assert sent == ["I am Asha", "Hello Asha", "what is my name?"]
    assert "this chat 200 in, 20 out" in shown and shown.endswith("Bye!\n")


def test_new_forgets_and_help_costs_nothing(provider, talk):
    fake = provider(["one", "two"])
    _, shown = talk("first", "/help", "/new", "second")
    assert len(fake.requests) == 2 and "/new      start" in shown
    assert [message["role"] for message in fake.requests[1]["messages"]] == ["system", "user"]


def test_a_provider_problem_does_not_end_the_chat(provider, talk):
    provider([404, "back again"])
    _, shown = talk("hi", "hi again")
    assert "no such model" in shown and "back again" in shown


def test_the_chat_goes_on_after_ctrl_c(provider, talk):
    call = ToolCall(id="c1", name="shell", arguments=ShellArguments(command="x").model_dump_json())
    fake = provider([call, "fine"])
    _, shown = talk("do it", KeyboardInterrupt(), "never mind")
    assert "Stopped." in shown and "fine" in shown
    assert [message["role"] for message in fake.requests[1]["messages"]] == [
        "system", "user", "assistant", "tool", "user",
    ]
    assert "interrupted" in fake.requests[1]["messages"][3]["content"]


def test_the_screen_does_not_mistake_output_for_styling():
    shown = io.StringIO()
    screen = Screen(Console(file=shown, width=100))
    screen.note("[red]list[0][/red]")
    assert shown.getvalue() == "[red]list[0][/red]\n"

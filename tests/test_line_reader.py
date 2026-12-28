import io
from collections.abc import Iterator
from pathlib import Path

import pytest
from prompt_toolkit.application import create_app_session
from prompt_toolkit.completion import CompleteEvent
from prompt_toolkit.document import Document
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput
from rich.console import Console

from services.chat_service import COMMANDS
from utils.line_reader import LineReader
from utils.screen import Screen

ENTER, CTRL_J, CTRL_C = "\r", "\n", "\x03"


@pytest.fixture
def press() -> Iterator:
    """press("text", ENTER) presses these keys on a pretend keyboard."""
    with create_pipe_input() as keyboard, create_app_session(input=keyboard, output=DummyOutput()):
        yield lambda *typed: keyboard.send_text("".join(typed))


def test_a_message_can_have_more_lines(press):
    press("first", CTRL_J, "second", ENTER)
    assert LineReader([]).read() == "first\nsecond"


def test_earlier_messages_come_back_also_after_a_restart(press):
    press("remember me", ENTER)
    LineReader([]).read()
    assert list(LineReader([]).session.history.load_history_strings()) == ["remember me"]
    assert (Path.home() / ".hspace" / "typed").exists()


@pytest.mark.parametrize("typed, offered", [("/re", ["/rewind"]), ("what is /re", []), ("hello", [])])
def test_commands_are_completed(press, typed, offered):
    completer = LineReader(list(COMMANDS)).session.completer
    assert [found.text for found in completer.get_completions(Document(typed), CompleteEvent())] == offered


def test_ctrl_c_leaves(press):
    press("half a mess", CTRL_C)
    with pytest.raises(KeyboardInterrupt):
        LineReader([]).read()


def test_the_screen_uses_it_only_for_a_person(press, monkeypatch):
    screen = Screen(Console(file=io.StringIO(), force_terminal=True))
    monkeypatch.setattr("sys.stdin", io.StringIO("piped\n"))
    assert screen.ask() == "piped" and screen.reader is None

    monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
    press("  typed  ", ENTER)
    assert screen.ask() == "typed" and screen.reader is not None

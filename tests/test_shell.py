import sys
import time

import pytest

from app import main
from config import settings
from models.pydantic_models import ShellArguments, ToolCall
from services.shell_service import command_environment, run_command
from utils.process_utils import WINDOWS

PYTHON = f'& "{sys.executable}"' if WINDOWS else f'"{sys.executable}"'


def shell_call(command: str) -> ToolCall:
    return ToolCall(id="1", name="shell", arguments=ShellArguments(command=command).model_dump_json())


def test_output_and_exit_code():
    result = run_command("echo hi")
    assert (result.output.strip(), result.exit_code) == ("hi", 0)
    assert run_command("exit 3").exit_code == 3


def test_commands_do_not_see_the_key():
    show = "echo $env:GEMINI_API_KEY" if WINDOWS else "echo $GEMINI_API_KEY"
    assert "test-key" not in run_command(show).output


def test_a_slow_command_is_stopped_with_everything_it_started(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    # The first program starts a second one and leaves, so the second has to be found another way.
    script = tmp_path / "start.py"
    script.write_text(
        "import subprocess, sys\n"
        "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
    )
    monkeypatch.setattr(settings, "COMMAND_TIMEOUT", 3)
    started = time.monotonic()
    assert run_command(f'{PYTHON} "{script}"').exit_code is None
    assert time.monotonic() - started < 15


@pytest.mark.parametrize("answer, ran", [("y", True), ("", False), ("no", False)])
def test_a_command_runs_only_after_a_yes(provider, capsys, monkeypatch, tmp_path, answer, ran):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("builtins.input", lambda: answer)
    fake = provider([shell_call("echo hello > made.txt"), "ok"])
    main(["make a file"])
    assert (tmp_path / "made.txt").exists() == ran
    assert ("The user said no" in capsys.readouterr().out) != ran
    assert fake.requests[0]["tools"][0]["function"]["parameters"]["required"] == ["command"]


def test_commands_do_not_get_the_python_folder_of_the_harness(monkeypatch):
    monkeypatch.setenv("PYTHONHOME", "ours")
    monkeypatch.setenv("UV_INTERNAL__PYTHONHOME", "ours")
    assert "PYTHONHOME" not in command_environment()
    monkeypatch.setenv("PYTHONHOME", "set by the user")
    assert command_environment()["PYTHONHOME"] == "set by the user"

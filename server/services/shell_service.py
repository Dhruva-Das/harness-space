import os
import subprocess

from config import settings
from models.pydantic_models import CommandResult, ShellArguments
from utils.process_utils import WINDOWS, ProcessGroup

SHELL_NAME = "PowerShell" if WINDOWS else "sh"

# What the model is told about the tool. Pydantic writes the description of the
# arguments, so it always matches the class that checks them later.
SHELL_TOOL = {
    "type": "function",
    "function": {
        "name": "shell",
        "description": f"Run a {SHELL_NAME} command on the user's computer.",
        "parameters": ShellArguments.model_json_schema(),
    },
}


def shell_line(command: str) -> list[str]:
    """The program to start for a command."""
    if WINDOWS:
        # Without this, Windows PowerShell garbles everything that isn't plain English.
        utf8 = "[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
        return ["powershell", "-NoProfile", "-NonInteractive", "-Command", utf8 + command]
    return ["sh", "-c", command]


def run_command(command: str) -> CommandResult:
    """Run a command in the current folder and return what it printed."""
    # Commands don't get to see our own settings, such as the API key.
    hidden = type(settings).model_fields
    process = subprocess.Popen(
        shell_line(command),
        env={name: value for name, value in os.environ.items() if name not in hidden},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        errors="replace",
        start_new_session=not WINDOWS,
    )
    group = ProcessGroup(process)
    try:
        output, _ = process.communicate(timeout=settings.COMMAND_TIMEOUT)
        return CommandResult(output=output, exit_code=process.returncode)
    except subprocess.TimeoutExpired:
        group.stop()
        output, _ = process.communicate()
        return CommandResult(output=output, exit_code=None)
    finally:
        group.close()

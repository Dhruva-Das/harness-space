import os
import subprocess

from config import settings
from models.pydantic_models import CommandResult, ShellArguments, Tool, ToolResult
from services.permission_service import shell_permission
from services.sandbox_service import sandboxed
from utils.process_utils import WINDOWS, ProcessGroup

SHELL_NAME = "PowerShell" if WINDOWS else "sh"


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
        sandboxed(shell_line(command)),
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


def use_shell(arguments: ShellArguments) -> ToolResult:
    """The shell tool: run the command and describe what happened."""
    result = run_command(arguments.command)
    text = result.output.rstrip() or "(no output)"
    if result.exit_code is None:
        text += f"\n[stopped after {settings.COMMAND_TIMEOUT:g} seconds]"
    elif result.exit_code != 0:
        text += f"\n[failed with exit code {result.exit_code}]"
    return ToolResult(text=text, ok=result.exit_code == 0)


shell_tool = Tool(
    name="shell",
    description=f"Run a {SHELL_NAME} command on the user's computer.",
    arguments=ShellArguments,
    run=use_shell,
    permission=shell_permission,
)

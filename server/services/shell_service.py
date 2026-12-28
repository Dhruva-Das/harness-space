import os
import subprocess
from functools import partial

from config import settings
from models.pydantic_models import CommandResult, Permission, ShellArguments, Tool, ToolResult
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


def command_environment() -> dict[str, str]:
    """The environment variables a command gets: all of them, except those that are only for us."""
    ours = set(type(settings).model_fields)  # such as the API key
    # uv points PYTHONHOME at our own Python. Any other version crashes with it.
    if os.environ.get("PYTHONHOME") == os.environ.get("UV_INTERNAL__PYTHONHOME"):
        ours |= {"PYTHONHOME", "UV_INTERNAL__PYTHONHOME"}
    return {name: value for name, value in os.environ.items() if name not in ours}


def run_command(command: str, given: str | None = None) -> CommandResult:
    """Run a command in the current folder and return what it printed. It can read `given` as its input."""
    process = subprocess.Popen(
        sandboxed(shell_line(command)),
        env=command_environment(),
        stdin=subprocess.DEVNULL if given is None else subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        errors="replace",
        start_new_session=not WINDOWS,
    )
    group = ProcessGroup(process)
    try:
        output, _ = process.communicate(given, timeout=settings.COMMAND_TIMEOUT)
        return CommandResult(output=output, exit_code=process.returncode)
    except subprocess.TimeoutExpired:
        group.stop()
        output, _ = process.communicate()
        return CommandResult(output=output, exit_code=None)
    finally:
        group.close()


def use_shell(arguments: ShellArguments) -> ToolResult:
    """The shell tool: run the command and describe what happened."""
    return describe_result(run_command(arguments.command))


def describe_result(result: CommandResult) -> ToolResult:
    """What a command printed, and how it ended if that was not well."""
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


def shell_tool_with(rules: dict[str, Permission]) -> Tool:
    """The shell tool, with the user's own rules about commands."""
    return shell_tool.model_copy(update={"permission": partial(shell_permission, rules=rules)})

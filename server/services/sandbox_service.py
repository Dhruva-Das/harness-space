import shutil
import subprocess
from functools import cache
from pathlib import Path

from config import settings
from utils.process_utils import WINDOWS

# Where the ChatGPT app and the VS Code extension keep their copy of Codex.
APP_FOLDERS = ("AppData/Local/OpenAI/Codex/bin/*", ".vscode/extensions/openai.chatgpt-*/bin/*")


def sandboxed(line: list[str]) -> list[str]:
    """
    The command line that runs another one inside the sandbox, if there is one.

    The permissions guess what a command does from its text. A sandbox doesn't
    care about the text: the operating system itself refuses to write outside
    the project and the folder for temporary files, and to use the internet.

    The sandbox is the one from Codex, which is open source. It works on
    Windows, Linux and Mac, and it can run any program, not only Codex.
    """
    return [*codex_line(find_codex()), *line] if has_sandbox() else line


def has_sandbox() -> bool:
    """Whether commands run in a sandbox."""
    return settings.SANDBOX and sandbox_works()


def codex_line(codex: Path) -> list[str]:
    """The beginning of a sandboxed command line; the command itself comes after it."""
    # mxc is the Windows sandbox that needs no administrator to set it up.
    options = ["-c", "windows.sandbox=mxc"] if WINDOWS else []
    return [str(codex), *options, "sandbox", "-P", ":workspace", "--"]


def find_codex() -> Path | None:
    """The Codex program: from the settings, from the PATH, or from one of its apps."""
    if settings.CODEX_PATH:
        return settings.CODEX_PATH
    name = "codex.exe" if WINDOWS else "codex"
    if found := shutil.which(name):
        return Path(found)
    copies = [copy for folder in APP_FOLDERS for copy in Path.home().glob(f"{folder}/{name}")]
    return max(copies, key=lambda copy: copy.stat().st_mtime, default=None)


@cache
def sandbox_works() -> bool:
    """Try it once. Codex can be there while the system lacks what its sandbox needs."""
    codex = find_codex()
    if codex is None:
        return False
    nothing = ["cmd", "/c", "exit 0"] if WINDOWS else ["true"]
    try:
        trial = subprocess.run([*codex_line(codex), *nothing], capture_output=True, stdin=subprocess.DEVNULL, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return trial.returncode == 0


def sandbox_note() -> str:
    """What the model has to know, so it doesn't waste time on commands that can't work."""
    if not has_sandbox():
        return ""
    return "Commands can only write in the current folder and have no internet. If one needs more, ask the user to run it."

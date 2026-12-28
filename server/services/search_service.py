import re
import subprocess
from fnmatch import fnmatch
from pathlib import Path

from models.pydantic_models import FindFilesArguments, SearchArguments, Tool, ToolResult
from services.file_service import holds_secrets
from utils.errors import ToolError
from utils.text_utils import one_line

MOST_FOUND = 100  # results in one answer
BIGGEST_FILE = 1_000_000  # bytes; anything larger is data and not code
SKIPPED_FOLDERS = {".git", ".venv", "venv", "node_modules", "__pycache__"}


def project_files(pattern: str) -> list[Path]:
    """The files of the project whose path or name fits the pattern, without what git ignores."""
    command = ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"]
    try:
        listed = subprocess.run(command, capture_output=True, timeout=10, check=True).stdout
        files = [Path(name) for name in listed.decode("utf-8", errors="replace").split("\0") if name]
    except (OSError, subprocess.SubprocessError):  # no git here
        files = [path.relative_to(Path.cwd()) for path in Path.cwd().rglob("*")]
        files = [path for path in files if not SKIPPED_FOLDERS & set(path.parts)]
    return sorted(
        path
        for path in set(files)
        if (fnmatch(path.as_posix(), pattern) or fnmatch(path.name, pattern))
        and path.is_file()
        and not path.is_symlink()  # it could lead out of the project
        and not holds_secrets(path)
    )


def find_files(arguments: FindFilesArguments) -> ToolResult:
    """The find_files tool: a list of paths."""
    return listed([path.as_posix() for path in project_files(arguments.files)], "files")


def search(arguments: SearchArguments) -> ToolResult:
    """The search tool: every line that fits, with its file and line number."""
    try:
        pattern = re.compile(arguments.pattern)
    except re.error as error:
        raise ToolError(f"That is not a valid regular expression: {error}") from None
    found = []
    for path in project_files(arguments.files):
        if path.stat().st_size > BIGGEST_FILE:
            continue
        content = path.read_bytes()
        if b"\0" in content:
            continue
        for number, line in enumerate(content.decode("utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                found.append(f"{path.as_posix()}:{number}: {one_line(line, 200)}")
    return listed(found, "lines")


def listed(found: list[str], what: str) -> ToolResult:
    """The results as text. A list that was cut says so, or the model would think it has seen everything."""
    if not found:
        return ToolResult(text=f"No {what} found.")
    text = "\n".join(found[:MOST_FOUND])
    if len(found) > MOST_FOUND:
        text += f"\n[the first {MOST_FOUND} of {len(found)} {what}; search for something more exact]"
    return ToolResult(text=text)


find_files_tool = Tool(
    name="find_files",
    description="List the files of the project, for example all *.py files.",
    arguments=FindFilesArguments,
    run=find_files,
    permission=lambda arguments: "allow",
)

search_tool = Tool(
    name="search",
    description="Find lines in the files of the project with a regular expression. Use this instead of the shell to search.",
    arguments=SearchArguments,
    run=search,
    permission=lambda arguments: "allow",
)

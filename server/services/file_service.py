from pathlib import Path

from models.pydantic_models import ReadFileArguments, Tool, ToolResult
from services.permission_service import read_permission
from services.seen_service import seen_files

LONGEST_LINE = 2000  # characters; minified files can put everything on one line


def holds_secrets(path: Path) -> bool:
    """Whether a file is a .env file. What the model reads is sent to its provider."""
    return path.name.startswith(".env") and path.name != ".env.sample"


def read_file(arguments: ReadFileArguments) -> ToolResult:
    """The read_file tool: one page of a text file, with line numbers."""
    path = Path(arguments.path).expanduser().resolve()
    if holds_secrets(path):
        return ToolResult(text=f"{path.name} holds secrets, so it can't be read.", ok=False)
    if not path.is_file():
        reason = "is a folder" if path.is_dir() else "does not exist"
        return ToolResult(text=f"{path} {reason}.", ok=False)

    content = path.read_bytes()
    if b"\0" in content:
        return ToolResult(text=f"{path} is not a text file.", ok=False)
    lines = content.decode("utf-8", errors="replace").splitlines()
    if not lines:
        seen_files.remember(path, content)
        return ToolResult(text="(the file is empty)")

    first = arguments.start_line
    if first > len(lines):
        return ToolResult(text=f"The file has only {len(lines)} lines.", ok=False)
    page = lines[first - 1 : first - 1 + arguments.line_count]
    last = first + len(page) - 1
    seen_files.remember(path, content)

    text = "\n".join(f"{number:>5}  {shorten(line)}" for number, line in enumerate(page, first))
    if last < len(lines):
        text += f"\n[lines {first} to {last} of {len(lines)}; go on with start_line={last + 1}]"
    return ToolResult(text=text)


def shorten(line: str) -> str:
    """Cut a line that is too long, and say so."""
    if len(line) <= LONGEST_LINE:
        return line
    return f"{line[:LONGEST_LINE]} [{len(line) - LONGEST_LINE} more characters]"


read_file_tool = Tool(
    name="read_file",
    description="Read a text file, one page at a time. Use this instead of the shell to read files.",
    arguments=ReadFileArguments,
    run=read_file,
    permission=read_permission,
)

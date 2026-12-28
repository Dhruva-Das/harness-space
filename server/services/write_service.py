import difflib
from pathlib import Path

from models.pydantic_models import EditFileArguments, FileChange, Tool, ToolResult, WriteFileArguments
from services.file_service import holds_secrets
from services.seen_service import seen_files
from utils.errors import ToolError


def plan_write(arguments: WriteFileArguments) -> FileChange:
    """What write_file would do. Nothing is saved yet."""
    path = checked_path(arguments.path)
    before = current_text(path) if path.exists() else None
    if before is not None and not seen_files.is_current(path):
        reason = "has changed since you read it" if seen_files.is_known(path) else "already exists"
        raise ToolError(f"{path} {reason}. Read it first, so that nothing in it gets lost.")
    return FileChange(path=path, before=before, after=plain_newlines(arguments.content))


def plan_edit(arguments: EditFileArguments) -> FileChange:
    """What edit_file would do. The old text has to match exactly, so nothing is changed by accident."""
    path = checked_path(arguments.path)
    if not path.exists():
        raise ToolError(f"{path} does not exist. Use write_file to create it.")
    before = current_text(path)
    old, new = plain_newlines(arguments.old_text), plain_newlines(arguments.new_text)

    if old == new:
        raise ToolError("old_text and new_text are the same, so there is nothing to change.")
    count = before.count(old)
    if count == 0:
        raise ToolError(
            "old_text is not in the file. Read the file again and copy the text exactly, "
            "with its spaces but without the line numbers."
        )
    if count > 1 and not arguments.replace_all:
        raise ToolError(
            f"old_text is in the file {count} times. Add the lines around it so that it fits "
            "one place, or set replace_all to change them all."
        )
    return FileChange(path=path, before=before, after=before.replace(old, new))


def checked_path(text: str) -> Path:
    """The full path, if it is somewhere we are willing to write."""
    path = Path(text).expanduser().resolve()
    if holds_secrets(path):
        raise ToolError(f"{path.name} holds secrets, so it can't be changed.")
    if path.is_dir():
        raise ToolError(f"{path} is a folder.")
    return path


def current_text(path: Path) -> str:
    """What is in the file now."""
    try:
        return plain_newlines(path.read_bytes().decode("utf-8"))
    except UnicodeDecodeError:
        raise ToolError(f"{path} is not UTF-8 text, so changing it would damage it.") from None


def plain_newlines(text: str) -> str:
    """Windows ends lines with two characters. The model only ever sees and sends one."""
    return text.replace("\r\n", "\n")


def save(change: FileChange) -> None:
    """Write the file. One with Windows line endings keeps them."""
    text = change.after
    if change.path.exists() and b"\r\n" in change.path.read_bytes():
        text = text.replace("\n", "\r\n")
    change.path.parent.mkdir(parents=True, exist_ok=True)
    change.path.write_text(text, encoding="utf-8", newline="")


def difference(change: FileChange) -> str:
    """The change as a list of removed (-) and added (+) lines."""
    title = f"new file {change.path}" if change.before is None else f"change {change.path}"
    lines = difflib.unified_diff(
        (change.before or "").splitlines(), change.after.splitlines(), lineterm="", n=2
    )
    return "\n".join([title, *list(lines)[2:]])  # the first two lines only repeat the name


def write_file(arguments: WriteFileArguments) -> ToolResult:
    """The write_file tool."""
    change = plan_write(arguments)
    save(change)
    seen_files.remember(change.path, change.path.read_bytes())
    return ToolResult(text=f"{'Created' if change.before is None else 'Replaced'} {change.path}")


def edit_file(arguments: EditFileArguments) -> ToolResult:
    """The edit_file tool."""
    change = plan_edit(arguments)
    was_current = seen_files.is_current(change.path)
    save(change)
    if was_current:  # otherwise there are changes in it that the model still has to read
        seen_files.remember(change.path, change.path.read_bytes())
    return ToolResult(text=f"Changed {change.path}")


write_file_tool = Tool(
    name="write_file",
    description="Create a file, or replace everything in it. To change a part, use edit_file.",
    arguments=WriteFileArguments,
    run=write_file,
    preview=lambda arguments: difference(plan_write(arguments)),
)

edit_file_tool = Tool(
    name="edit_file",
    description="Replace one piece of text in a file. Read the file first.",
    arguments=EditFileArguments,
    run=edit_file,
    preview=lambda arguments: difference(plan_edit(arguments)),
)

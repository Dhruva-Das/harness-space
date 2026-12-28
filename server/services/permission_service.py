import re
from pathlib import Path

from models.pydantic_models import Permission, ReadFileArguments, ShellArguments

# Commands that only list things. Commands that show what is in a file are not
# here, because they would also show a .env file; read_file knows better.
SAFE_COMMANDS = (
    "ls", "dir", "gci", "get-childitem", "pwd", "get-location", "test-path", "get-command", "which",
    "select-object", "sort-object", "measure-object", "format-table", "format-list", "out-string",
    "git status", "git log", "git diff", "git ls-files", "git branch --show-current",
)  # fmt: skip

# Commands that can do damage nobody can undo, and that no coding job needs.
BLOCKED_COMMANDS = re.compile(
    r"(sudo|su|dd|mkfs\S*|diskpart|format|format-volume|clear-disk"
    r"|shutdown|reboot|stop-computer|restart-computer"
    r"|git\s+push\b.*\s(-f|--force\S*)|git\s+reset\b.*\s--hard|git\s+clean)(\.exe)?(\s.*)?"
)

# Anything outside these characters, such as $ ( ) > or `, can hide a second command,
# a variable or a file that gets written.
PLAIN_COMMAND = re.compile(r"[\w\s\-./\\:*?,=|;&\"'~^]*", re.ASCII)

# Harmless looking arguments that are not: env: lists every environment variable,
# \\server connects to another computer, and these git options write or read other files.
SPECIAL_ARGUMENT = re.compile(r"\w\w+:|\\\\|//|--(ou|no-i|ext)")


def shell_permission(arguments: ShellArguments, rules: dict[str, Permission] | None = None) -> Permission:
    """
    Decide from the text of a command whether it may run. `rules` are the user's own.

    This only decides how often you are asked. It is not a wall: a command can
    be written in endless ways, so everything we don't recognize is asked about.
    """
    commands = split_commands(arguments.command)
    answers = {judge(command, rules or {}) for command in commands}
    if "block" in answers:
        return "block"
    plain = PLAIN_COMMAND.fullmatch(arguments.command) and not SPECIAL_ARGUMENT.search(arguments.command.lower())
    if plain and answers == {"allow"}:
        return "allow"
    return "ask"


def split_commands(line: str) -> list[str]:
    """
    Every command on a line, in small letters.

    It also cuts inside quotes, where the shell would not. That is fine: too
    many pieces can only lead to a question that was not needed.
    """
    pieces = re.split(r"[;|&\n]", line.lower())
    return [" ".join(piece.split()) for piece in pieces if piece.strip()]


def judge(command: str, rules: dict[str, Permission]) -> Permission:
    """One command on its own. The blocked ones stay blocked, and of the user's rules the strictest wins."""
    if BLOCKED_COMMANDS.fullmatch(command):
        return "block"
    fitting = {answer for rule, answer in rules.items() if covers(rule, command)}
    for answer in ("block", "ask", "allow"):
        if answer in fitting:
            return answer
    return "allow" if any(covers(safe, command) for safe in SAFE_COMMANDS) else "ask"


def covers(rule: str, command: str) -> bool:
    """Whether a rule is about a command: the same words at the start, then any arguments."""
    rule = " ".join(rule.lower().split())
    return command == rule or command.startswith(rule + " ")


def read_permission(arguments: ReadFileArguments) -> Permission:
    """The project is what the model is here for. Other files on the computer are yours."""
    path = Path(arguments.path).expanduser().resolve()
    return "allow" if path.is_relative_to(Path.cwd().resolve()) else "ask"

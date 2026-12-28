def shorten_middle(text: str, limit: int) -> str:
    """Cut the middle out of a long text. Errors are usually at the end, so both ends stay."""
    if len(text) <= limit:
        return text
    half = limit // 2
    return f"{text[:half]}\n[... {len(text) - 2 * half} characters left out ...]\n{text[-half:]}"


def first_lines(text: str, count: int) -> str:
    """The beginning of a text, for showing on the screen."""
    lines = text.splitlines()
    if len(lines) <= count:
        return text
    return "\n".join([*lines[:count], f"... {len(lines) - count} more lines"])


def one_line(text: str, limit: int) -> str:
    """The beginning of a text on a single line, for use in a list."""
    line = " ".join(text.split())
    return line if len(line) <= limit else line[: limit - 3] + "..."

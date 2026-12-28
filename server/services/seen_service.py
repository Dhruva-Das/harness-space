import hashlib
from pathlib import Path


class SeenFiles:
    """
    Which files the model knows, and what was in them at that moment.

    The conversation keeps the text the model has read, but the file on the
    disk goes on changing: you edit it, or a command does. Comparing the two
    tells us when the model is working from an old copy.
    """

    def __init__(self) -> None:
        self.fingerprints: dict[Path, str] = {}

    def remember(self, path: Path, content: bytes) -> None:
        """The model knows this file now."""
        self.fingerprints[path] = fingerprint(content)

    def forget_all(self) -> None:
        """A new chat starts, so the model knows nothing."""
        self.fingerprints.clear()

    def is_known(self, path: Path) -> bool:
        """Whether the model has seen this file, even if it has changed since."""
        return path in self.fingerprints

    def is_current(self, path: Path) -> bool:
        """Whether the file is still the way the model last saw it."""
        try:
            return self.fingerprints.get(path) == fingerprint(path.read_bytes())
        except OSError:
            return False  # it was deleted or can't be opened

    def outdated(self) -> list[Path]:
        """The files that are different from what the model remembers."""
        return [path for path in self.fingerprints if not self.is_current(path)]


def fingerprint(content: bytes) -> str:
    """A short code for a content. The same content always gives the same code."""
    return hashlib.sha256(content).hexdigest()


seen_files = SeenFiles()

import os
import subprocess
from datetime import datetime

from models.pydantic_models import LiveFacts, Message, PlanStep
from services.seen_service import seen_files

SHOWN_FILES = 10  # after a big change, such as another branch, the list could be very long


def live_message(plan: list[PlanStep] | None = None) -> Message:
    """
    Facts that change all the time, as a message for the end of a request.

    It is made fresh for every request and never kept, so the model can't read
    an old one. It goes last because providers charge less for a beginning
    they have seen before, and a clock at the top would make it new each time.
    """
    facts = current_facts()
    lines = [f"Time: {facts.time:%A %d %B %Y, %H:%M}"]
    if facts.branch:
        lines.append(f"Git branch: {facts.branch}, with {facts.changed_files} changed files")
    if facts.outdated:
        lines.append("Different from when you last read or wrote them:")
        lines += [f"- {path}" for path in facts.outdated[:SHOWN_FILES]]
        if len(facts.outdated) > SHOWN_FILES:
            lines.append(f"- and {len(facts.outdated) - SHOWN_FILES} more")
    if plan:
        lines.append("Your plan:")
        lines += [step.line() for step in plan]
    return Message(role="user", content="<live>\n" + "\n".join(lines) + "\n</live>")


def current_facts() -> LiveFacts:
    """Look at the clock, at the files the model knows and at git."""
    facts = LiveFacts(time=datetime.now(), outdated=seen_files.outdated())
    try:
        status = subprocess.run(
            ["git", "status", "--porcelain=v2", "--branch"],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=3,
            check=True,
            env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},  # only look, don't get in git's way
        )
    except (OSError, subprocess.SubprocessError):
        return facts  # no git here, which is fine

    for line in status.stdout.splitlines():
        if line.startswith("# branch.head "):
            facts.branch = line.removeprefix("# branch.head ")
        elif not line.startswith("#"):
            facts.changed_files += 1
    return facts

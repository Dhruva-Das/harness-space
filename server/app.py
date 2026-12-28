import argparse
from pathlib import Path

from pydantic import BaseModel

from config import settings
from models.pydantic_models import Message, Tool
from services.agent_service import run_agent
from services.file_service import read_file_tool
from services.model_service import ModelError
from services.shell_service import SHELL_NAME, shell_tool
from services.toolbox import Toolbox


def system_prompt() -> str:
    """The instructions for the model, with the facts about this computer filled in."""
    template = settings.PROMPT_PATH.read_text(encoding="utf-8")
    return template.format(folder=Path.cwd(), shell=SHELL_NAME)


def confirm(tool: Tool, arguments: BaseModel) -> bool:
    """Show the user what the model wants to do and ask whether it may."""
    print(f"\nThe model wants to use {tool.name}:")
    for name, value in arguments.model_dump().items():
        print(f"  {name}: {value}")
    return input("Allow it? [y/N] ").strip().lower() in ("y", "yes")


def main(arguments: list[str] | None = None) -> None:
    """Give the agent one task and let it work until it is done."""
    parser = argparse.ArgumentParser(description="A coding agent harness")
    parser.add_argument("prompt", nargs="+", help="what you want done")
    options = parser.parse_args(arguments)

    toolbox = Toolbox([shell_tool, read_file_tool])
    messages = [
        Message(role="system", content=system_prompt()),
        Message(role="user", content=" ".join(options.prompt)),
    ]
    try:
        spent = run_agent(messages, toolbox, confirm, show=print)
    except ModelError as error:
        raise SystemExit(str(error)) from None
    except KeyboardInterrupt:
        raise SystemExit("\nStopped.") from None
    print(f"[{spent.prompt_tokens} tokens in, {spent.completion_tokens} out]")


# main entry point
if __name__ == "__main__":
    main()

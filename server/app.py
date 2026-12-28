import argparse
from pathlib import Path

from pydantic import BaseModel

from config import settings
from models.pydantic_models import Message, Tool
from services.file_service import read_file_tool
from services.model_service import ModelError, ask_model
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
    """Send one prompt to the model, print the reply and run what it asks for."""
    parser = argparse.ArgumentParser(description="A coding agent harness")
    parser.add_argument("prompt", nargs="+", help="what you want done")
    options = parser.parse_args(arguments)

    toolbox = Toolbox([shell_tool, read_file_tool])
    messages = [
        Message(role="system", content=system_prompt()),
        Message(role="user", content=" ".join(options.prompt)),
    ]
    try:
        reply = ask_model(messages, tools=toolbox.definitions())
    except ModelError as error:
        raise SystemExit(str(error)) from None

    if reply.text:
        print(reply.text)
    for call in reply.tool_calls:
        print(toolbox.run(call, confirm).text)
    print(f"[{reply.usage.prompt_tokens} tokens in, {reply.usage.completion_tokens} out]")


# main entry point
if __name__ == "__main__":
    main()

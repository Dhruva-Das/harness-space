import argparse
from pathlib import Path

from pydantic import ValidationError

from config import settings
from models.pydantic_models import Message, ShellArguments, ToolCall
from services.model_service import ModelError, ask_model
from services.shell_service import SHELL_NAME, SHELL_TOOL, run_command


def system_prompt() -> str:
    """The instructions for the model, with the facts about this computer filled in."""
    template = settings.PROMPT_PATH.read_text(encoding="utf-8")
    return template.format(folder=Path.cwd(), shell=SHELL_NAME)


def handle_call(call: ToolCall) -> None:
    """Run the command the model asked for, if the user agrees."""
    if call.name != "shell":
        print(f"The model asked for a tool that doesn't exist: {call.name}")
        return
    try:
        arguments = ShellArguments.model_validate_json(call.arguments)
    except ValidationError as error:
        print(f"The model asked for a command in the wrong way: {error.errors()[0]['msg']}")
        return

    print(f"\nThe model wants to run:\n  {arguments.command}")
    if input("Run it? [y/N] ").strip().lower() not in ("y", "yes"):
        print("Not run.")
        return

    result = run_command(arguments.command)
    print(result.output.rstrip() or "(no output)")
    if result.exit_code is None:
        print(f"[stopped after {settings.COMMAND_TIMEOUT:g} seconds]")
    elif result.exit_code != 0:
        print(f"[failed with exit code {result.exit_code}]")


def main(arguments: list[str] | None = None) -> None:
    """Send one prompt to the model, print the reply and run what it asks for."""
    parser = argparse.ArgumentParser(description="A coding agent harness")
    parser.add_argument("prompt", nargs="+", help="what you want done")
    options = parser.parse_args(arguments)

    messages = [
        Message(role="system", content=system_prompt()),
        Message(role="user", content=" ".join(options.prompt)),
    ]
    try:
        reply = ask_model(messages, tools=[SHELL_TOOL])
    except ModelError as error:
        raise SystemExit(str(error)) from None

    if reply.text:
        print(reply.text)
    for call in reply.tool_calls:
        handle_call(call)
    print(f"[{reply.usage.prompt_tokens} tokens in, {reply.usage.completion_tokens} out]")


# main entry point
if __name__ == "__main__":
    main()

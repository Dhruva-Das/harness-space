import argparse

from config import settings
from models.pydantic_models import Message
from services.model_service import ModelError, ask_model


def main(arguments: list[str] | None = None) -> None:
    """Send one prompt to the model and print the reply."""
    parser = argparse.ArgumentParser(description="A coding agent harness")
    parser.add_argument("prompt", nargs="+", help="what you want done")
    options = parser.parse_args(arguments)

    messages = [
        Message(role="system", content=settings.PROMPT_PATH.read_text(encoding="utf-8")),
        Message(role="user", content=" ".join(options.prompt)),
    ]
    try:
        reply = ask_model(messages)
    except ModelError as error:
        raise SystemExit(str(error)) from None
    print(reply.text)
    print(f"[{reply.usage.prompt_tokens} tokens in, {reply.usage.completion_tokens} out]")


# main entry point
if __name__ == "__main__":
    main()

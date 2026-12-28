from collections.abc import Callable

from pydantic import BaseModel

from config import settings
from models.pydantic_models import Message, Tool, Usage
from services.model_service import ask_model
from services.toolbox import Toolbox
from utils.text_utils import first_lines, shorten_middle

SHOWN_LINES = 10  # of each result on the screen; the model gets more


def run_agent(
    messages: list[Message],
    toolbox: Toolbox,
    confirm: Callable[[Tool, BaseModel], bool],
    show: Callable[[str], None],
) -> Usage:
    """
    Work on the user's request until the model has nothing left to do.

    Ask the model, run the tools it wants, tell it what happened, ask again.
    A reply without tool calls is the final answer. Everything said along the
    way is added to `messages`, because the model itself remembers nothing.
    """
    spent = Usage()
    for _ in range(settings.MAX_ROUNDS):
        reply = ask_model(messages, tools=toolbox.definitions())
        spent += reply.usage
        messages.append(Message(role="assistant", content=reply.text, tool_calls=reply.tool_calls))
        if reply.text:
            show(reply.text)
        if not reply.tool_calls:
            return spent

        for call in reply.tool_calls:
            result = toolbox.run(call, confirm)
            text = hide_key(shorten_middle(result.text, settings.MAX_RESULT_LENGTH))
            show(first_lines(text, SHOWN_LINES))
            messages.append(Message(role="tool", content=text, tool_call_id=call.id))

    show(f"[stopped after {settings.MAX_ROUNDS} rounds; the job may not be finished]")
    return spent


def hide_key(text: str) -> str:
    """Take our own API key out of a result, in case a command printed it."""
    return text.replace(settings.GEMINI_API_KEY.get_secret_value(), "[hidden]")

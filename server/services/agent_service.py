from config import settings
from models.pydantic_models import Message, Usage
from services.live_service import live_message
from services.model_service import ask_model
from services.toolbox import Toolbox
from utils.screen import Screen
from utils.text_utils import shorten_middle


def run_agent(messages: list[Message], toolbox: Toolbox, screen: Screen) -> Usage:
    """
    Work on the user's request until the model has nothing left to do.

    Ask the model, run the tools it wants, tell it what happened, ask again.
    A reply without tool calls is the final answer. Everything said along the
    way is added to `messages`, because the model itself remembers nothing.
    """
    spent = Usage()
    for _ in range(settings.MAX_ROUNDS):
        with screen.thinking():
            reply = ask_model([*messages, live_message()], tools=toolbox.definitions())
        spent += reply.usage
        messages.append(Message(role="assistant", content=reply.text, tool_calls=reply.tool_calls))
        if reply.text:
            screen.reply(reply.text)
        if not reply.tool_calls:
            return spent

        for call in reply.tool_calls:
            result = toolbox.run(call, screen.confirm)
            text = hide_key(shorten_middle(result.text, settings.MAX_RESULT_LENGTH))
            screen.result(result.model_copy(update={"text": text}))
            messages.append(Message(role="tool", content=text, tool_call_id=call.id))

    screen.note(f"Stopped after {settings.MAX_ROUNDS} rounds; the job may not be finished.")
    return spent


def hide_key(text: str) -> str:
    """Take our own API key out of a result, in case a command printed it."""
    return text.replace(settings.GEMINI_API_KEY.get_secret_value(), "[hidden]")

from config import settings
from models.pydantic_models import Message, Usage
from services.compact_service import compact, is_worth_it
from services.history_service import History
from services.live_service import live_message
from services.model_service import ModelError, ask_model
from services.plan_service import current_plan
from services.seen_service import seen_files
from services.toolbox import Toolbox
from utils.screen import Screen
from utils.text_utils import shorten_middle


def run_agent(history: History, toolbox: Toolbox, screen: Screen, rounds: int | None = None) -> Usage:
    """
    Work on the user's request until the model has nothing left to do.

    Ask the model, run the tools it wants, tell it what happened, ask again.
    A reply without tool calls is the final answer. Everything said along the
    way is added to the history, because the model itself remembers nothing.
    """
    rounds = rounds or settings.MAX_ROUNDS
    spent = Usage()
    for _ in range(rounds):
        if history.size > settings.MAX_CONTEXT and is_worth_it(history):
            spent += make_room(history, screen)
        live = live_message(current_plan(history.messages))
        with screen.thinking():
            reply = ask_model([*history.messages, live], tools=toolbox.definitions())
        spent += reply.usage
        history.count(reply.usage)
        history.size = reply.usage.prompt_tokens
        history.add(Message(role="assistant", content=reply.text, tool_calls=reply.tool_calls))
        if reply.text:
            screen.reply(reply.text)
        if not reply.tool_calls:
            return spent

        for call in reply.tool_calls:
            result = toolbox.run(call, screen.confirm)
            if result.usage:
                spent += result.usage
                history.count(result.usage)
            text = hide_key(shorten_middle(result.text, settings.MAX_RESULT_LENGTH))
            screen.result(call, result.model_copy(update={"text": text}))
            files = seen_files.take_new()
            history.add(Message(role="tool", content=text, tool_call_id=call.id, files=files, plan=result.plan))

    screen.note(f"Stopped after {rounds} rounds; the job may not be finished.")
    return spent


def make_room(history: History, screen: Screen) -> Usage:
    """Summarize the older messages. If that fails, going on with a long chat is better than stopping."""
    before = len(history.messages)
    try:
        with screen.thinking("summarizing"):
            spent = compact(history)
    except ModelError as error:
        screen.note(f"The chat could not be summarized, so it stays as it is. {error}")
        return Usage()
    if spent is None:
        screen.note("There is nothing to summarize yet.")
        return Usage()
    screen.note(f"The older part of this chat is a summary now: {before} messages became {len(history.messages)}.")
    return spent


def hide_key(text: str) -> str:
    """Take our own API key out of a result, in case a command printed it."""
    return text.replace(settings.GEMINI_API_KEY.get_secret_value(), "[hidden]")

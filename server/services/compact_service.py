from config import settings
from models.pydantic_models import Message, Usage
from services.history_service import History
from services.model_service import ModelError, ask_model
from services.plan_service import current_plan
from services.seen_service import seen_files
from utils.text_utils import shorten_middle

KEPT_SHARE = 0.25  # of the conversation, from the end; the rest becomes the summary
RESULT_LENGTH = 2000  # characters of each tool result that the summary is made from

INSTRUCTIONS = """\
You get the older part of a conversation between a user and a programming assistant. \
It is about to be deleted. Write the notes the assistant needs to go on as if it \
still remembered everything:
- what the user wants, with every wish and correction, in their own words where it matters
- what was decided and why, and what was tried but did not work
- which files were read or changed, and what matters about them
- what is finished, what is not, and what comes next
Use exact names, paths and error messages. Don't call anything finished unless the \
conversation shows it. Write only the notes."""

INTRODUCTION = """\
[Notes on the earlier part of this conversation. It was removed to save space, with \
the files in it, so read a file again before you change it.]

"""


def compact(history: History) -> Usage | None:
    """
    Replace the older part of a long conversation with a summary of it.

    Every request sends the whole conversation, so a long one is slow and
    expensive, and at some point it no longer fits. A summary loses details,
    so this is done rarely and then for a large part at once.

    Returns the tokens it took, or None if there was nothing worth replacing.
    """
    cut = cut_point(history.messages)
    older = history.messages[1:cut]  # the first message has the instructions
    if len(older) < 2:
        return None

    request = [Message(role="system", content=INSTRUCTIONS), Message(role="user", content=as_text(older))]
    reply = ask_model(request, tools=[])
    if not reply.text.strip():
        raise ModelError("The model returned an empty summary.")

    history.count(reply.usage)
    plan = current_plan(older) or None  # the only thing that must survive word for word
    history.summarize(cut, Message(role="user", content=INTRODUCTION + reply.text, plan=plan, summary=True))
    seen_files.restore(history.messages)
    return reply.usage


def is_worth_it(history: History) -> bool:
    """
    Whether enough was said since the last summary to make another one.

    The instructions and the tools are in every request too, and no summary
    makes those shorter. If they fill the limit alone, we would otherwise
    summarize the summary again before every single request.
    """
    new = sum(size(message) for message in history.messages[1:] if not message.summary)
    return new * 2 >= settings.MAX_CONTEXT  # characters against tokens: about an eighth of the limit


def cut_point(messages: list[Message]) -> int:
    """
    The place of the first message to keep.

    That is never a tool result: a result has to stay together with the
    message that asked for it, or the provider refuses the conversation.
    """
    room = sum(size(message) for message in messages[1:]) * KEPT_SHARE
    cut = len(messages)
    if messages[-1].role == "user":  # a question nobody has answered yet always stays
        cut -= 1
    for place in range(len(messages) - 1, 0, -1):
        room -= size(messages[place])
        if room < 0:
            break
        if messages[place].role != "tool":
            cut = min(cut, place)
    return cut


def size(message: Message) -> int:
    """How long a message is, with the tool calls in it."""
    return len(message.content) + sum(len(call.arguments) for call in message.tool_calls)


def as_text(messages: list[Message]) -> str:
    """The conversation as one text, so the model describes it instead of joining in."""
    parts = []
    for message in messages:
        text = shorten_middle(message.content, RESULT_LENGTH) if message.role == "tool" else message.content
        calls = [f"(asks for {call.name}: {call.arguments})" for call in message.tool_calls]
        parts.append("\n".join([f"## {message.role}", text, *calls]))
    return "\n\n".join(parts)

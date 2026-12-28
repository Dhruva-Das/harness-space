from models.pydantic_models import Report
from services.chat_service import Chat
from services.model_service import ModelError
from utils.record_screen import RecordScreen


def run_for_program(chat: Chat, screen: RecordScreen, prompt: str) -> Report:
    """Do one task and describe the outcome as data. A failure is part of the report."""
    before = chat.history.spent
    error = None
    try:
        chat.send(prompt)
    except ModelError as problem:
        error = str(problem)
    last = chat.history.messages[-1]
    if error is None and last.role != "assistant":
        error = "It stopped before the task was done, because it ran out of rounds."
    return Report(
        ok=error is None,
        answer=last.content if error is None else "",
        error=error,
        tools=screen.tools,
        notes=screen.notes,
        usage=chat.history.spent - before,
    )

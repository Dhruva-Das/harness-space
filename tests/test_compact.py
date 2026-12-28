import pytest

from app import main
from config import settings
from models.pydantic_models import Message, PlanStep, ToolCall
from services.compact_service import cut_point
from services.history_service import History, load_history, saved_chats
from services.seen_service import seen_files
from test_chat import talk  # noqa: F401


@pytest.fixture(autouse=True)
def in_a_project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def said(role: str, length: int = 10, **more: object) -> Message:
    return Message(role=role, content="x" * length, **more)


def asks(number: int) -> Message:
    return said("assistant", 0, tool_calls=[ToolCall(id=str(number), name="t", arguments="{}")])


def test_the_cut_never_separates_a_result_from_its_call():
    messages = [said("system"), said("user"), asks(1), said("tool", 500), asks(2), said("tool"), said("tool", 100)]
    assert cut_point(messages) == 4
    messages[-1] = said("tool", 400)  # too long to keep, so its call goes too
    assert cut_point(messages) == 7


def test_an_open_question_always_stays():
    messages = [said("system"), said("user"), said("assistant"), said("user", 5000)]
    assert cut_point(messages) == 3


def test_a_long_chat_is_summarized_and_goes_on(provider, talk, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "MAX_CONTEXT", 1000)
    fake = provider(["long answer " * 50, "short", "THE NOTES", "still here"])
    fake.sizes = [100, 1200, 50, 100]
    chat, shown = talk("first question", "second", "third")
    assert "is a summary now: 6 messages became 5" in shown

    request = fake.requests[2]  # the one for the summary
    assert "tools" not in request and "first question" in request["messages"][1]["content"]
    after = [message["content"] for message in fake.requests[3]["messages"]]
    assert "THE NOTES" in after[1] and after[-1] == "third" and "first question" not in str(after)

    again = load_history(saved_chats()[0].file, chat.history.messages[0])
    assert again.messages == chat.history.messages and again.spent == chat.history.spent


def test_the_plan_survives_and_old_files_are_forgotten(provider, tmp_path):
    from services.compact_service import compact

    provider(["notes"])
    steps = [PlanStep(text="bake", status="doing")]
    history = History([
        said("system"), said("user"), asks(1),
        said("tool", 900, tool_call_id="1", plan=steps, files={tmp_path / "a.txt": "abc"}), said("assistant"),
    ])  # fmt: skip
    seen_files.restore(history.messages)
    compact(history)
    assert [message.summary for message in history.messages] == [False, True, False]
    assert history.messages[1].plan == steps and not seen_files.is_known(tmp_path / "a.txt")


def test_a_failed_summary_changes_nothing(provider, talk):  # noqa: F811
    provider(["long answer " * 50, "short", 500, 500, 500, ""])
    chat, shown = talk("first", "second", "/compact")
    assert "stays as it is" in shown and len(chat.history.messages) == 5


def test_compact_by_hand_and_no_rewind_into_a_summary(provider, talk):  # noqa: F811
    provider(["long answer " * 50, "short", "THE NOTES"])
    chat, shown = talk("/compact", "first", "second", "/compact", "/rewind", "")
    assert "nothing to summarize" in shown and "is a summary now" in shown
    assert "[Notes on" not in shown and "  1  second" in shown


def test_a_limit_that_the_tools_alone_fill_does_not_summarize_forever(provider, talk, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "MAX_CONTEXT", 1000)
    fake = provider(["long answer " * 50, "THE NOTES", "a", "b", "c"])
    fake.sizes = [1500] * 5
    _, shown = talk("first", "second", "third", "fourth")
    assert len(fake.requests) == 5 and shown.count("is a summary now") == 1 and "nothing to" not in shown


def test_a_resumed_chat_knows_its_size(provider, monkeypatch):
    monkeypatch.setattr(settings, "MAX_CONTEXT", 1000)
    fake = provider(["long answer " * 50, "short", "THE NOTES", "fine"])
    fake.sizes = [100, 1200, 50, 100]
    main(["first"])
    main(["--resume", "second"])
    main(["--resume", "third"])
    assert "THE NOTES" in fake.requests[3]["messages"][1]["content"]

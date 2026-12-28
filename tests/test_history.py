import pytest

from app import main
from models.pydantic_models import Message, ReadFileArguments, ToolCall
from services.history_service import History, chats_folder, load_history, saved_chats
from services.seen_service import seen_files
from test_chat import talk  # noqa: F401

SYSTEM = Message(role="system", content="instructions")


@pytest.fixture(autouse=True)
def in_a_project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def sent(fake, number: int = -1) -> list[str]:
    """What was said in a request, without the instructions."""
    return [message["content"] for message in fake.requests[number]["messages"][1:]]


def test_resume_goes_on_where_the_last_chat_stopped(provider, talk, capsys):  # noqa: F811
    fake = provider(["Hello Asha", "Your name is Asha"])
    talk("I am Asha")
    main(["--resume", "what is my name?"])
    assert sent(fake) == ["I am Asha", "Hello Asha", "what is my name?"]
    out = capsys.readouterr().out
    assert "Hello Asha" in out and "this chat 200 in, 20 out" in out
    assert len(saved_chats()) == 1


def test_resume_without_a_chat_starts_one(provider, capsys):
    provider(["hi"])
    main(["--resume", "hello"])
    assert "no saved chat" in capsys.readouterr().out


def test_chats_lists_only_this_folder_and_opens_one(provider, talk, tmp_path, monkeypatch):  # noqa: F811
    fake = provider(["a", "b", "c", "d"])
    other = tmp_path / "other"
    other.mkdir()
    monkeypatch.chdir(other)
    talk("elsewhere")
    monkeypatch.chdir(tmp_path)
    _, shown = talk("about\ncooking", "/new", "about painting", "/chats", "9", "/chats", "2", "go on")
    assert "elsewhere" not in shown and "Nothing changed." in shown
    assert "about cooking" in shown
    assert sent(fake)[-1] == "go on" and len(sent(fake)) == 3


def test_an_unused_chat_leaves_no_file(talk):  # noqa: F811
    _, shown = talk("/chats", "/rewind", "/exit")
    assert shown.count("nothing to choose from") == 2 and not chats_folder().exists()


def test_rewind_forgets_from_that_message_on_also_after_reopening(provider, talk):  # noqa: F811
    fake = provider(["one", "two", "three", "four"])
    talk("first", "second", "/rewind", "2", "other", "/exit")
    assert sent(fake) == ["first", "one", "other"]
    main(["--resume", "last"])
    assert sent(fake) == ["first", "one", "other", "three", "last"]
    assert "second" in saved_chats()[0].file.read_text(encoding="utf-8")  # the file keeps it


def test_a_crash_costs_only_the_last_line(tmp_path):
    file = tmp_path / "chat.jsonl"
    call = ToolCall(id="c", name="shell", arguments="{}", extra_content={"google": {"x": "y"}})
    history = History([SYSTEM], file)
    history.add(Message(role="user", content="café"))
    history.add(Message(role="assistant", content="", tool_calls=[call]))
    history.add(Message(role="tool", content="result", tool_call_id="c"))
    file.write_bytes(file.read_bytes()[:-10])

    again = load_history(file, SYSTEM)
    assert again.messages == history.messages[:3]
    again.add(Message(role="user", content="more"))
    assert load_history(file, SYSTEM).messages == again.messages


def test_an_interrupted_tool_call_is_answered_when_the_chat_is_opened(provider):
    file = chats_folder() / "chat.jsonl"
    history = History([SYSTEM], file)
    history.add(Message(role="user", content="go"))
    history.add(Message(role="assistant", content="", tool_calls=[ToolCall(id="c", name="x", arguments="{}")]))
    fake = provider(["ok"])
    main(["--resume", "and?"])
    assert [message["role"] for message in fake.requests[0]["messages"]] == [
        "system", "user", "assistant", "tool", "user",
    ]


def test_the_model_hears_about_changes_made_while_the_chat_was_closed(provider, monkeypatch, tmp_path):
    monkeypatch.setattr("builtins.input", lambda: "y")
    (tmp_path / "a.txt").write_text("old")
    read = ToolCall(id="1", name="read_file", arguments=ReadFileArguments(path="a.txt").model_dump_json())
    fake = provider([read, "ok", "ok", "ok"])
    main(["read a.txt"])
    seen_files.forget_all()  # as if the program was closed
    main(["--resume", "hi"])
    (tmp_path / "a.txt").write_text("new")
    main(["--resume", "hi"])
    assert ["Different" in block for block in fake.live] == [False, False, False, True]


def test_rewinding_also_forgets_the_files_read_since(provider, talk, tmp_path):  # noqa: F811
    (tmp_path / "a.txt").write_text("text")
    history = History([SYSTEM], chats_folder() / "chat.jsonl")
    history.add(Message(role="user", content="read it"))
    history.add(Message(role="tool", content="text", tool_call_id="1", files={tmp_path / "a.txt": "abc"}))
    seen_files.restore(history.messages)
    assert seen_files.is_known(tmp_path / "a.txt")
    talk("/chats", "1", "/rewind", "1")
    assert not seen_files.is_known(tmp_path / "a.txt")


def test_other_files_in_the_folder_are_ignored(tmp_path):
    chats_folder().mkdir(parents=True)
    (chats_folder() / "empty.jsonl").write_text("")
    (chats_folder() / "notes.jsonl").write_text("hello\n")
    assert saved_chats() == []

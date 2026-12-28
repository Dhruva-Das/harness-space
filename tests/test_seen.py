import pytest

from models.pydantic_models import (
    EditFileArguments,
    ReadFileArguments,
    ShellArguments,
    ToolCall,
    WriteFileArguments,
)
from services.chat_service import Chat
from services.file_service import read_file, read_file_tool
from services.live_service import live_message
from services.seen_service import seen_files
from services.shell_service import shell_tool
from services.toolbox import Toolbox
from services.write_service import edit_file, write_file
from utils.errors import ToolError
from utils.screen import Screen


@pytest.fixture
def file(tmp_path):
    path = tmp_path / "a.txt"
    path.write_text("one\ntwo\n")
    return path


def read(path, **more: int) -> None:
    read_file(ReadFileArguments(path=str(path), **more))


def edit(path, old_text: str, new_text: str) -> None:
    edit_file(EditFileArguments(path=str(path), old_text=old_text, new_text=new_text))


def test_a_file_is_listed_until_the_model_reads_it_again(file):
    file.write_text("changed before it was read\n")
    assert "Different" not in live_message().content
    read(file)
    assert "Different" not in live_message().content
    file.write_text("changed after\n")
    assert f"- {file}" in live_message().content and f"- {file}" in live_message().content
    read(file)
    assert "Different" not in live_message().content


def test_saving_the_same_text_is_not_a_change_but_deleting_is(file):
    read(file)
    file.write_text("one\ntwo\n")
    assert seen_files.outdated() == []
    file.unlink()
    assert seen_files.outdated() == [file]


def test_a_failed_read_does_not_count(file):
    read(file, start_line=99)
    assert not seen_files.is_known(file)


def test_what_the_model_writes_itself_is_not_news(file, tmp_path):
    read(file)
    edit(file, "two", "2")
    write_file(WriteFileArguments(path=str(tmp_path / "new.txt"), content="x"))
    write_file(WriteFileArguments(path=str(tmp_path / "new.txt"), content="y"))
    assert seen_files.outdated() == []


def test_an_edit_does_not_hide_a_change_by_someone_else(file):
    read(file)
    file.write_text("ONE\ntwo\n")
    edit(file, "two", "2")
    assert file.read_text() == "ONE\n2\n" and seen_files.outdated() == [file]


def test_write_does_not_replace_what_the_model_has_not_seen(file):
    arguments = WriteFileArguments(path=str(file), content="new")
    with pytest.raises(ToolError, match="already exists"):
        write_file(arguments)
    read(file)
    file.write_text("work by the user")
    with pytest.raises(ToolError, match="changed since you read it"):
        write_file(arguments)
    assert file.read_text() == "work by the user"
    read(file)
    write_file(arguments)
    assert file.read_text() == "new"


def test_a_long_list_is_cut(tmp_path):
    for number in range(13):
        path = tmp_path / f"{number}.txt"
        path.write_text("a")
        read(path)
        path.write_text("b")
    text = live_message().content
    assert text.count("- ") == 11 and "- and 3 more" in text


def test_the_model_hears_about_it_in_the_same_task(provider, monkeypatch, file):
    monkeypatch.setattr("builtins.input", lambda: "y")
    arguments = ReadFileArguments(path=str(file)).model_dump_json()
    change = ShellArguments(command=f"echo changed > '{file}'").model_dump_json()
    fake = provider([
        ToolCall(id="1", name="read_file", arguments=arguments),
        ToolCall(id="2", name="shell", arguments=change),
        "done",
    ])
    chat = Chat(Toolbox([read_file_tool, shell_tool]), Screen())
    chat.send("go")
    assert ["Different" in block for block in fake.live] == [False, False, True]
    chat.start_over()
    assert "Different" not in live_message().content
